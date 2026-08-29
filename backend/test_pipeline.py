import requests, time, json

r = requests.post('http://localhost:8000/api/jobs', json={
    'url': 'https://www.youtube.com/watch?v=UF8uR6Z6KLc',
    'clip_count': 2,
    'min_len': 15,
    'max_len': 60,
    'subtitle_style': 'bold_karaoke_yellow',
    'color_filter': 'none',
    'auto_reframe': True,
    'language': 'en'
})
print('Submit:', r.status_code, r.json())
job_id = r.json()['job_id']

for i in range(60):
    time.sleep(5)
    s = requests.get(f'http://localhost:8000/api/jobs/{job_id}').json()
    status = s['status']
    progress = s['progress']
    print(f'[{i*5}s] {status}: {progress}')
    if status in ('done', 'error'):
        print('FINAL:')
        print(json.dumps(s, indent=2))
        break
