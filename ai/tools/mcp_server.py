#!/usr/bin/env python3
"""MCP server (stdio) so KoboldAI Lite can use the library tools."""
import json, sys
import ask, libtools as L          # ask also connects the search by meaning to the AI
def reply(i, **kw): sys.stdout.write(json.dumps({'jsonrpc': '2.0', 'id': i, **kw}) + '\n'); sys.stdout.flush()
for line in sys.stdin:
    try: m = json.loads(line)
    except ValueError: continue
    i, meth, p = m.get('id'), m.get('method'), m.get('params') or {}
    if i is None: continue
    if meth == 'initialize': reply(i, result={'protocolVersion': p.get('protocolVersion', '2024-11-05'), 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'library', 'version': '1.0'}})
    elif meth == 'ping': reply(i, result={})
    elif meth == 'tools/list': reply(i, result={'tools': [{'name': t['function']['name'], 'description': t['function']['description'], 'inputSchema': t['function']['parameters']} for t in L.TOOLS]})
    elif meth == 'tools/call':
        try:
            text, src = L.call(p.get('name'), p.get('arguments') or {})
            reply(i, result={'content': [{'type': 'text', 'text': (f"SOURCE: {src['title']} - {src['where']}\n" if src else '') + text}]})
        except Exception as e: reply(i, result={'content': [{'type': 'text', 'text': f'Error: {e}'}], 'isError': True})
    else: reply(i, error={'code': -32601, 'message': 'unknown method'})
