"""Frozen short-answer generator. Receives only encoder tokens."""
import hashlib
import math
from pathlib import Path
import time

import numpy as np
import onnxruntime as ort

ENCODER = "encoder_model_quantized.onnx"
DECODER = "decoder_model_quantized.onnx"
MAX_NEW = 16


def ids_key(ids):
    return hashlib.sha256(np.asarray(ids,dtype="<u4").tobytes()).hexdigest()


def sessions(folder, threads=2):
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.add_session_config_entry("session.intra_op.allow_spinning","0")
    opts = {"sess_options":options,"providers":["CPUExecutionProvider"]}
    return (ort.InferenceSession(str(Path(folder)/ENCODER),**opts),
            ort.InferenceSession(str(Path(folder)/DECODER),**opts))


def generate(models, input_ids, tokenizer):
    if not input_ids or len(input_ids)>512 or input_ids[-1] != 1:
        raise ValueError("Expected a complete encoder sequence ending in EOS")
    enc,dec=models
    x=np.asarray([input_ids],dtype=np.int64)
    mask=np.ones_like(x)
    output=[]
    logprob=[]
    wall0,cpu0=time.perf_counter(),time.process_time()
    hidden=enc.run(["last_hidden_state"],{"input_ids":x,"attention_mask":mask})[0]
    for _ in range(MAX_NEW):
        y=np.asarray([[0,*output]],dtype=np.int64)
        logits=dec.run(["logits"],{"input_ids":y,"encoder_attention_mask":mask,"encoder_hidden_states":hidden})[0][0,-1].astype(np.float64)
        token=int(np.argmax(logits))
        score=float(logits[token])
        logprob.append(-math.log(float(np.exp(logits-score).sum())))
        output.append(token)
        if token==1:
            break
    cpu = time.process_time()-cpu0
    elapsed = time.perf_counter()-wall0
    return {"text":tokenizer.decode(output,skip_special_tokens=True), "generated_ids":output,
            "mean_logprob":sum(logprob)/len(logprob),"steps":len(output),"ended_eos":output[-1]==1,
            "wall_seconds":elapsed,"cpu_seconds":cpu}
