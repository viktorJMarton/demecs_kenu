"""Run the real calendar template and scripts with fixed tours and no database."""
import datetime
import json
import os
from pathlib import Path
import re
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from jinja2 import Environment
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'flaskr/static'
TEMPLATES = ROOT / 'flaskr/templates'
TOURS = [
    dict(id=index, title='Test tour', date=datetime.date.fromisoformat(day),
         time='09:30', description='Test', difficulty='Test', price=1000,
         location='Test', participants=5, max_participants=38, images=[])
    for index, day in enumerate(['2026-12-05', '2026-12-06', '2027-01-16'], 1)
]


class CalendarHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == '/':
            source = (TEMPLATES / 'partials/calendar_modal.html').read_text(encoding='utf-8')
            # Use the production script tag, so an unpinned CDN reference fails the test.
            tag = next(line for line in (TEMPLATES / 'base.html').read_text(encoding='utf-8').splitlines()
                       if '<script' in line and 'cally' in line)
            env = Environment(autoescape=True)
            tag = env.from_string(tag).render(url_for=lambda _, filename: '/static/' + filename)
            body = env.from_string(source).render(tours=[] if 'empty' in query else TOURS)
            data = (f'<!doctype html><html><head>{tag}<style>.hidden{{display:none}}</style></head>'
                    f'<body><input type="checkbox" id="my_modal_7" checked>{body}'
                    '<script id="initial-tours-json" type="application/json">[]</script>'
                    '<script src="/static/calendar-modal.js"></script></body></html>').encode()
            content_type = 'text/html; charset=utf-8'
        elif url.path == '/api/tours':
            matches = [tour for tour in TOURS if tour['date'].isoformat() == query.get('date', [''])[0]]
            data = json.dumps(matches, default=lambda value: value.isoformat()).encode()
            content_type = 'application/json'
        elif url.path in ['/static/vendor/cally-0.10.1.js', '/static/calendar-modal.js']:
            data = (STATIC / url.path.removeprefix('/static/')).read_bytes()
            content_type = 'application/javascript'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class CalendarNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), CalendarHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f'http://127.0.0.1:{cls.server.server_port}'
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel=os.getenv('PLAYWRIGHT_CHANNEL') or None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.page = self.browser.new_page()
        self.errors = []
        self.external_requests = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.page.clock.set_fixed_time(datetime.datetime(2026, 11, 29, 12, tzinfo=datetime.timezone.utc))

        def local_only(route):
            if route.request.url.startswith(self.base_url + '/'):
                route.continue_()
            else:
                self.external_requests.append(route.request.url)
                route.abort()
        self.page.route('**/*', local_only)

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])
        self.assertEqual(self.external_requests, [])

    def month(self, expected, count):
        self.page.wait_for_function('(month) => document.querySelector("#cally-calendar").focusedDate?.slice(0,7) === month', arg=expected)
        expect(self.page.locator('#tours-container .tour-item')).to_have_count(count)
        if count:
            expect(self.page.locator('#tours-container .tour-item').first).to_have_attribute('data-tour-month', expected)
        dates = self.page.locator('#tours-container .tour-item').evaluate_all('(items) => items.map(item => item.dataset.tourMonth)')
        self.assertEqual(dates, [expected] * count)

    def nav(self, direction):
        self.page.locator(f'#cally-calendar [slot={direction}]').click()

    def test_months_and_year_boundary_in_both_directions(self):
        self.page.goto(self.base_url)
        self.month('2026-12', 2)
        self.nav('next')
        self.month('2027-01', 1)
        self.nav('next')
        self.month('2027-02', 0)
        expect(self.page.locator('#tours-container [role=status]')).to_be_visible()
        self.nav('previous')
        self.month('2027-01', 1)
        self.nav('previous')
        self.month('2026-12', 2)
        self.nav('previous')
        self.month('2026-11', 0)
        self.nav('next')
        self.month('2026-12', 2)

    def test_day_selection_keeps_month_and_remaining_seats(self):
        self.page.goto(self.base_url)
        self.month('2026-12', 2)
        days = self.page.locator('calendar-month button.tour-day')
        expect(days).to_have_count(2)
        days.filter(has_text=re.compile('^5$')).click()
        self.month('2026-12', 1)
        expect(self.page.locator('#tours-container')).to_contain_text('33 hely maradt')
        self.nav('next')
        self.month('2027-01', 1)
        self.nav('previous')
        self.month('2026-12', 2)

    def test_no_tours_still_allows_month_navigation(self):
        self.page.goto(self.base_url + '/?empty=1')
        self.month('2026-11', 0)
        expect(self.page.locator('#tours-container [role=status]')).to_be_visible()
        self.nav('next')
        self.month('2026-12', 0)
        self.nav('previous')
        self.month('2026-11', 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
