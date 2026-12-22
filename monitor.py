import os, re, sys, json
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from datetime import datetime, timezone, timedelta

URLS = {
    'Bhramaramba': 'https://in.bookmyshow.com/cinemas/HYD/bhramaramba-70mm-a-c-4k-dolby-kukatpally/buytickets/BRKH/20261224',
    'Mallikarjuna': 'https://in.bookmyshow.com/cinemas/HYD/mallikarjuna-70mm-a-c-dts-kukatpally/buytickets/MAHM/20261224',
}
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; ShowtimeMonitor/1.0)', 'Cache-Control': 'no-cache'}

def send(message):
    token, chat = os.environ['TELEGRAM_BOT_TOKEN'], os.environ['TELEGRAM_CHAT_ID']
    data = json.dumps({'chat_id': chat, 'text': message, 'disable_web_page_preview': True}).encode()
    request = Request(f'https://api.telegram.org/bot{token}/sendMessage', data=data, headers={'Content-Type': 'application/json'})
    with urlopen(request, timeout=20) as response:
        if not json.load(response).get('ok'): raise RuntimeError('Telegram rejected the message')

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []; self.hidden = 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'): self.hidden += 1
    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self.hidden: self.hidden -= 1
    def handle_data(self, data):
        if not self.hidden: self.parts.append(data.strip())

def parse(html):
    parser = TextExtractor()
    parser.feed(html)
    text = ' '.join(parser.parts)
    # Restrict extraction to the Dada section before the page footer.
    match = re.search(r'\bDada\s*\(\s*UA\s*16\s*\+\s*\)', text, re.I)
    if not match: raise ValueError('Could not locate Dada listing; page format may have changed or access may be blocked')
    section = text[match.end():].split('Cinemas in Hyderabad', 1)[0]
    if not re.search(r'Telugu\s*,?\s*2D', section, re.I): raise ValueError('Could not verify Telugu 2D listing')
    times = re.findall(r'\b(0?[1-9]|1[0-2]):([0-5]\d)\s*([AP])\.?M\.?\b', section, re.I)
    if not times: raise ValueError('No showtimes found; unable to verify page')
    result = []
    for hour, minute, meridiem in times:
        h = int(hour) % 12 + (12 if meridiem.upper() == 'P' else 0)
        if h < 11: result.append(f'{int(hour)}:{minute} {meridiem.upper()}M')
    return list(dict.fromkeys(result))

def main():
    if '--test-alert' in sys.argv:
        send('Dada ticket monitor test: Telegram alerts are working. This is not a ticket alert.')
        print('Test alert sent.')
        return
    if datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat() > '2026-12-24':
        print('Show date has passed; no further checks needed.')
        return
    found, errors = [], []
    for theatre, url in URLS.items():
        try:
            with urlopen(Request(url, headers=HEADERS), timeout=25) as response:
                times = parse(response.read().decode('utf-8', errors='replace'))
            print(f'{theatre}: ' + (', '.join(times) if times else 'no early show listed'))
            if times: found.append((theatre, times, url))
        except Exception as exc:
            errors.append(f'{theatre}: {type(exc).__name__}: {str(exc)[:180]}')
            print(errors[-1], file=sys.stderr)
    if found:
        message = '🎬 Dada early show LISTED — Thu 24 Dec\n\n'
        message += '\n\n'.join(f'{theatre}: {", ".join(times)}\n{url}' for theatre, times, url in found)
        message += '\n\nOpen BookMyShow now to check seats and price. Listings can change; availability is not verified.'
        send(message)
    if errors:
        # A failed workflow raises visibility in GitHub; Telegram also signals impaired monitoring.
        send('⚠️ Dada monitor could not check one or more theatres:\n' + '\n'.join(errors) + '\nCheck the GitHub Actions log and BookMyShow directly.')
        sys.exit(1)

if __name__ == '__main__': main()
