"""Open the CLI output offline and compare both plans on the same scale."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rumbo.demo import create_demo


@unittest.skipUnless(os.environ.get('RUMBO_BROWSER_TESTS') == '1',
                     'set RUMBO_BROWSER_TESTS=1 with Playwright and Chromium installed')
class TimelineBrowserTests(unittest.TestCase):
    def test_keyboard_touch_layout_and_network(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as app:
            root = Path(tmp)
            create_demo(root)
            spec = root / 'days.json'
            spec.write_text(json.dumps(dict(start='2027-01-11', days_off=['2027-01-13'],
                            workdays=dict(accessibility=1, dependencies=2, docs=1, review=4, release=2),
                            deadline='2027-01-18', not_before={'accessibility': '2027-01-14'})))
            data = subprocess.check_output([sys.executable, '-m', 'rumbo', '--root', tmp,
                        'impact', '--schedule', str(spec), '--deadline-options', '--timeline',
                        '--if-accepted', 'review'], timeout=10)
            report = root / 'offline.html'
            report.write_bytes(data)
            browser = app.chromium.launch()
            page = browser.new_page(offline=True, has_touch=True)
            requests, errors = [], []
            page.on('request', lambda req: requests.append(req.resource_type))
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
            page.goto(report.as_uri())
            for width in (1440, 390, 320):
                page.set_viewport_size(dict(width=width, height=960))
                self.assertTrue(page.locator('.current').is_visible())
                self.assertEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                self.assertIn('1 workday late', page.locator('.current .metrics').inner_text())
                track = page.locator('.current .track').first.bounding_box()
                bar = page.locator('.current .bar').first.bounding_box()
                self.assertAlmostEqual(bar['width'] / track['width'], 4 / 6, delta=.06)
                page.locator('[for=preview]').tap()
                self.assertFalse(page.locator('.current').is_visible())
                self.assertEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                self.assertIn('1 workday early', page.locator('.preview .metrics').inner_text())
                self.assertEqual(page.locator('.preview .bar').count(), 4)
                self.assertEqual(track['width'], page.locator('.preview .track').first.bounding_box()['width'])
                task = page.locator('.preview summary').first
                task.press('Enter')
                self.assertIn('Jan 12, 2027', page.locator('.preview .detail').first.inner_text())
                page.locator('.preview .options summary').tap()
                self.assertIn('No additional assumptions', page.locator('.preview .options p').inner_text())
                folder = os.environ.get('RUMBO_SCREENSHOT_DIR')
                if folder:
                    Path(folder).mkdir(exist_ok=True, parents=True)
                    page.screenshot(path=str(Path(folder) / f'timeline-{width}.png'), full_page=True)
                task.press('Enter')
                page.locator('.preview .options summary').press('Enter')
                page.locator('#preview').press('ArrowLeft')
                self.assertTrue(page.locator('.current').is_visible())
            limited = root / 'slots.html'
            limited.write_bytes(subprocess.check_output([
                sys.executable, '-m', 'rumbo', '--root', tmp, 'impact', '--schedule', str(spec),
                '--slots', '2', '--timeline', '--if-accepted', 'review'], timeout=10))
            page.goto(limited.as_uri())
            for width in (1440, 320):
                page.set_viewport_size(dict(width=width, height=960))
                self.assertEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                self.assertIn('2 slots', page.locator('.current .limits').inner_text())
                self.assertIn('out of reach', page.locator('.current .limits').inner_text())
                self.assertEqual(page.locator('.current .bar.delayed').count(), 1)
                page.locator('.current summary:has(.delayed)').tap()
                detail = page.locator('.current details[open] .detail').inner_text()
                self.assertIn('3 workdays after', detail)
                self.assertNotIn('of slack', detail)
                page.locator('.current details[open] summary').press('Enter')
                page.locator('[for=preview]').tap()
                self.assertIn('1 workday early', page.locator('.preview .metrics').inner_text())
                self.assertNotIn('out of reach', page.locator('.preview .limits').inner_text())
                page.locator('#preview').press('ArrowLeft')
            self.assertEqual(requests, ['document', 'document'])
            self.assertEqual(errors, [])
            browser.close()
