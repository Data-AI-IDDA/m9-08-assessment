import urllib.request
import json

url = 'http://localhost:11434/api/chat'
data = {
    "model": "minimax-m3:cloud",
    "messages": [
        {"role": "user", "content": "Hello!"}
    ],
    "stream": False
}

req = urllib.request.Request(url, data=json.dumps(data).encode('utf-8'), headers={'Content-Type': 'application/json'})
try:
    with urllib.request.urlopen(req) as response:
        result = json.loads(response.read().decode('utf-8'))
        print(result['message']['content'])
except Exception as e:
    print(f"Error: {e}")
