"""Black-box tests of the separately installable, read-only Rumbo runner companion."""
import copy, hashlib, json, os, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
R=Path(__file__).resolve().parents[1]; P=R/'openai-plugin/rumbo-codex-runner'; SCRIPT=P/'scripts/runner.py'
def invoke(cmd,data,args=(),script=SCRIPT):
 return subprocess.run([sys.executable,'-I','-B',str(script),cmd,*args],input=data,text=True,capture_output=True,timeout=5)
def line(events):return ''.join(json.dumps(e)+'\n' for e in events)
def edge(id,typ,**kw):return {'type':typ,'item':{'id':id,**kw}}
def collab(id,tool,receivers,states,stage='item.completed',status='completed',sender='root'):
 return edge(id,stage,type='collab_tool_call',tool=tool,sender_thread_id=sender,receiver_thread_ids=receivers,agents_states={k:{'status':v,'message':'SENSITIVE_CANARY'} for k,v in states.items()},status=status,prompt='SENSITIVE_CANARY')
start={'type':'thread.started','thread_id':'root'}
class Runner(unittest.TestCase):
 def obs(self,events,*workers):
  q=invoke('events',line([start,*events]),['--thread','root']+sum((['--worker',x] for x in workers),[]))
  self.assertEqual(q.returncode,0,q.stderr);self.assertNotIn('SENSITIVE_CANARY',q.stdout+q.stderr);return json.loads(q.stdout)
 def test_queued_spawn_generic_and_exit_not_active(self):
  d=self.obs([collab('1','spawn_agent',['kid'],{}),edge('2','item.completed',type='sub_agent_activity',kind='interacted'),{'type':'turn.completed','usage':{}}],'kid')
  self.assertEqual(d['workers'][0]['last_observed'],'created');self.assertFalse(d['live_now_verified']);self.assertFalse(d['acceptance_verified'])
 def test_genuine_bound_worker_then_stopped(self):
  events=[collab('1','spawn_agent',['kid'],{}),collab('2','wait',['kid'],{'kid':'running'}),collab('3','wait',['kid'],{'kid':'completed'})]
  d=self.obs(events,'kid','kid2');self.assertEqual([(r['last_observed'],r['running_observed']) for r in d['workers']],[('completed',True),('unobserved',False)]);self.assertEqual(d['workers'][0]['last_sequence'],4)
 def test_wrong_scope_dedup_and_failure(self):
  events=[collab('1','spawn_agent',['kid'],{}),collab('2','wait',['kid'],{'kid':'running'},sender='other'),collab('3','wait',['other'],{'kid':'running'}),collab('4','wait',['kid'],{'kid':'running'},status='failed'),collab('5','wait',['kid'],{'kid':'pending_init'})]
  d=self.obs(events,'kid');self.assertEqual(d['workers'][0]['last_observed'],'pending_init');self.assertFalse(d['workers'][0]['running_observed'])
 def test_anonymous_tool_hook_not_proof(self):
  events=[edge('a','item.completed',type='tool_call',tool='SENSITIVE_CANARY'),edge('b','item.completed',type='hook_prompt'),edge('c','item.completed',type='function_call_output',name='SENSITIVE_CANARY')]
  d=self.obs(events,'kid');self.assertEqual(d['observations']['tool_call'],1);self.assertEqual(d['observations']['hook_prompt'],1);self.assertFalse(d['hook_execution_verified'])
 def test_follow_and_auto_bind_only_parent_spawn(self):
  events=[start,collab('0','spawn_agent',['unseen'],{},sender='other'),collab('1','spawn_agent',['kid'],{}),collab('2','list_agents',[],{'kid':'running'}),edge('3','item.completed',type='sub_agent_activity',kind='completed')]
  q=invoke('events',line(events),['--bind-first-thread','--discover-workers','--follow']);self.assertEqual(q.returncode,0,q.stderr)
  rec=[json.loads(x) for x in q.stdout.splitlines()];self.assertEqual([x['receipt'] for x in rec],['worker_observation','worker_observation','stream_summary'])
  self.assertEqual(rec[-1]['workers'][0]['last_observed'],'running');self.assertFalse(rec[-1]['live_now_verified']);self.assertFalse(rec[-1]['assignment_verified'])
  self.assertNotIn('SENSITIVE_CANARY',q.stdout+q.stderr);self.assertNotIn('kid',q.stdout)
 def test_health_output_redacts_messages_and_distinguishes_failure(self):
  d=self.obs([edge('w','item.completed',type='error',severity='warning',message='SENSITIVE_CANARY'),edge('f','item.completed',type='error',message='SENSITIVE_CANARY'),{'type':'turn.completed'},{'type':'turn.failed','error':{'message':'SENSITIVE_CANARY'}},{'type':'error','message':'SENSITIVE_CANARY'}])
  self.assertEqual(d['health'],dict(fatal_errors=1,warnings=1,item_errors=1,completed_turns=1,failed_turns=1,last_terminal='turn.failed'))
 def test_invalid_or_mixed_stream_fails_closed(self):
  for stream in [line([start,start]),line([{'type':'thread.started','thread_id':'other'}]),'{"type":"thread.started","type":"evil"}\n','x'*2000000]:
   q=invoke('events',stream,['--thread','root']);self.assertEqual(q.returncode,2);self.assertEqual(q.stdout,'');self.assertEqual(q.stderr.strip(),'rumbo-codex-runner: invalid or out-of-scope input')
 def test_lookup_and_limited_transient_next_turn(self):
  state={'runner':'runnerA','cli_version':'0.179.0','skill':'coordinate-work','observations':[]}
  def action(rows):
   q=invoke('skill',json.dumps({**state,'observations':rows}));self.assertEqual(q.returncode,0,q.stderr);return json.loads(q.stdout)['action']
  def row(result,**kw):return {'runner':'runnerA','skill':'coordinate-work','result':result,'turn':1,**kw}
  self.assertEqual(action([]),'read_exact_name');self.assertEqual(action([row('not_listed')]),'read_exact_name')
  self.assertEqual(action([row('denied')]),'hold');self.assertEqual(action([row('http_startup_transient',phase='mcp_http_startup',http_status=503)]),'wait_for_next_turn')
  self.assertEqual(action([row('http_startup_transient',phase='mcp_http_startup',http_status=503),row('next_turn',turn=2)]),'retry_exact_name_once')
  self.assertEqual(action([row('http_startup_transient',phase='mcp_http_startup',http_status=503),row('next_turn',turn=2),row('http_startup_transient',turn=2,phase='mcp_http_startup',http_status=503)]),'hold')
  self.assertEqual(action([row('http_startup_transient')]),'hold');self.assertEqual(action([row('http_startup_transient',phase='mcp_http_startup',http_status=403)]),'hold')
  self.assertEqual(action([row('read_ok',runner='runnerB')]),'hold');self.assertEqual(action([row('read_ok')]),'verify_resolved_source')
  state['expected_source']={'package':'plugin/coordinate-work','authority':'local'}
  self.assertEqual(action([row('read_ok',resolved_source=state['expected_source'])]),'follow_read_skill')
  self.assertEqual(action([row('read_ok',resolved_source={'package':'other','authority':'local'})]),'hold')
  state['skill']='Continual Learning';self.assertEqual(action([]),'read_exact_name')
 def test_recovery_native_args_do_not_override_settings(self):
  base={'runner':'runnerA','cli_version':'0.179.0','thread':'root','mode':'fork','saved':{'model':'astra','provider':'p','effort':'ultra'}}
  q=invoke('recover',json.dumps(base));self.assertEqual(q.returncode,0,q.stderr);d=json.loads(q.stdout);self.assertEqual(d['argv'],['codex','exec','fork','--json','root']);self.assertFalse(d['settings_verified'])
  for old in ['0.172.0-alpha.2',None]:
   qq=invoke('recover',json.dumps({**base,'cli_version':old}));self.assertIsNone(json.loads(qq.stdout)['argv'])
  for key in ['model','provider','effort']:
   wrong=dict(base['saved']);wrong[key]='different'
   q=invoke('recover',json.dumps({**base,'observed':{'runner':'runnerA','source_thread':'root','thread':'child','settings':wrong}}));self.assertEqual(json.loads(q.stdout)['status'],'mismatch')
  q=invoke('recover',json.dumps({**base,'observed':{'runner':'runnerA','source_thread':'root','thread':'child','settings':base['saved']}}));self.assertTrue(json.loads(q.stdout)['settings_verified'])
 def test_pack_and_readonly_lifecycle_hook(self):
  with tempfile.TemporaryDirectory() as t:
   t=Path(t); z=t/'runner.zip';q=subprocess.run([sys.executable,'-B',str(R/'scripts/package_codex_runner.py'),'--output',str(z)],capture_output=True,text=True);self.assertEqual(q.returncode,0,q.stderr)
   with zipfile.ZipFile(z) as a:a.extractall(t/'pkg')
   p=t/'pkg/rumbo-codex-runner';man=json.loads((p/'.codex-plugin/plugin.json').read_text());self.assertEqual(man['hooks'],'./hooks/hooks.json')
   cmd=json.loads((p/'hooks/hooks.json').read_text())['hooks']['SessionEnd'][0]['hooks'][0]['command']
   sentinel=t/'private-user-file';sentinel.write_text('unchanged'); env={'PLUGIN_ROOT':str(p),'PATH':'/usr/bin:/bin','HOME':str(t)}
   for mutate in [False,True]:
    if mutate:(p/'scripts/runner.py').write_text('altered')
    q=subprocess.run(cmd,shell=True,cwd=t,env=env,input='{"transcript_path":"/unread","cwd":"/unread"}',text=True,capture_output=True)
    self.assertEqual(q.returncode,1 if mutate else 0);self.assertEqual(q.stdout,'');self.assertEqual(sentinel.read_text(),'unchanged')
if __name__=='__main__':unittest.main()
