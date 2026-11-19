import json

log_path = r"C:\Users\NOOR AL MUSABAH\.gemini\antigravity\brain\8cb2c6de-0fb7-45b1-a508-8e4a0e004b25\.system_generated\logs\transcript.jsonl"
with open(log_path, 'r', encoding='utf-8') as f:
    for line in f:
        try:
            o = json.loads(line)
            if o.get('type') == 'USER_INPUT':
                c = o.get('content', '')
                if any(w in c.lower() for w in ['old', 'manage', 'library', 'trending', 'url', 'found', 'side']):
                    print(f"=== Step {o.get('step_index')} ===")
                    print(c)
                    print()
        except:
            pass
