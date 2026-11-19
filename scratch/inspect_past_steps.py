import json

log_path = r"C:\Users\NOOR AL MUSABAH\.gemini\antigravity\brain\8cb2c6de-0fb7-45b1-a508-8e4a0e004b25\.system_generated\logs\transcript.jsonl"
with open(log_path, 'r', encoding='utf-8') as f:
    for line in f:
        try:
            o = json.loads(line)
            idx = o.get('step_index')
            if idx in [1994, 4404, 4481, 4198]:
                print("=== Step", idx, "===")
                print("Thinking:", o.get('thinking', '')[:400])
                print("Content:", o.get('content', '')[:400])
                print()
        except:
            pass
