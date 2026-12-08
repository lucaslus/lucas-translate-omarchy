"""Private UI fixture. It never invokes desktop tools, keyrings or remote services."""
import json
import os
from pathlib import Path
import sys
import threading
import time

lock = threading.Lock()
state = {
    'translation_mode': 'multi',
    'usage': {'service_order':['YoudaoDict','DeepLApi','AI','Bing','DeepLFree'],'history_enabled':True,'history_days':0,'history_limit':0,'ocr_cleanup':False,'selection_clipboard_auto_translate':False},
    'preferences': {'language': 'en'},
    'services': {key: True for key in ['youdao', 'bing', 'deepl']},
    'ai': {'enabled': False, 'base_url': 'http://localhost:11434/v1', 'model': '', 'has_api_key': False},
    'official': {'enabled': False, 'pro': False, 'has_api_key': False},
    'routing': {'rules': [{'from': 'en', 'to': 'zh-Hans'}, {'from': 'zh-Hans', 'to': 'en'}], 'fallback': 'zh-Hans'},
}
shortcuts = {key: 'Super+Ctrl+Shift+' + letter for key, letter in
             [('input','I'), ('toggle','T'), ('selection','D'), ('screenshot','S'), ('ocr','C'), ('annotate','P')]}
history = [{'id':i, 'text':'record ' + str(i), 'result':'translated record ' + str(i), 'service':'Bing'} for i in range(1, 61)]
for row in history:
    row['details'] = [{'service':provider,'text':row['text'],'paragraphs':[row['result']],'error':None,'detected_from':'en','detected_to':'zh-Hans'} for provider in ['Bing','AI']]
favorites = []
counts = {}
last = {}
mode = ''


def emit(value):
    with lock:
        print(json.dumps(value, ensure_ascii=False), flush=True)


def reply(identity, data=None, error=None):
    emit({'id':identity, 'ok':error is None, **({'data':data} if error is None else {'error':error})})


def event(identity, kind, data):
    emit({'event':'translation', 'data':{'request_id':identity, 'kind':kind, 'data':data}})


def translate(identity, params):
    services = [params['only']] if params.get('only') else ['YoudaoDict','Bing']
    if 'exclude' in params:
        services = [service for service in services if service not in params['exclude']]
    elif not params.get('only') and state['translation_mode'] == 'single':
        services = [next(service for service in state['usage']['service_order'] if service in services)]
    target = params.get('to', 'auto')
    event(identity,'start',{'services':services,'from':'en','to': 'zh-Hans' if target == 'auto' else target})
    if params['text'] == 'hang fixture':
        return
    if params['text'] == 'slow fixture':
        time.sleep(0.15)
    results=[]
    for service in services:
        error = params['text'] == 'failure fixture' and service == 'Bing' and not params.get('only')
        data = {'service':service,'text':params['text'],'paragraphs':[] if error else ['translated: ' + params['text']],
                'detected_from':'en','detected_to':'zh-Hans','error':'fixture unavailable' if error else None}
        if service == 'YoudaoDict':
            data['dict'] = {'word':params['text'],'meanings':[['int.','fixture meaning']], 'uk_phonetic':'həˈləʊ','uk_speech':'https://dict.youdao.com/dictvoice?audio=hello&type=1'}
        event(identity,'result',data); results.append(data)
    event(identity,'done',{})
    if not params.get('only') and 'exclude' not in params:
        history.insert(0, {'id':1000+len(history),'text':params['text'],'result':'translated: '+params['text'],'service':'Bing','details':results})


emit({'event':'ready','data':{'protocol':1,'version':'test'}})
for line in sys.stdin:
    message = json.loads(line)
    identity, method, params = message['id'], message['method'], message.get('params') or {}
    counts[method] = counts.get(method,0) + 1
    last[method] = {key:value for key,value in params.items() if key != 'api_key'}
    if method == 'tests.mode':
        mode = params.get('mode',''); reply(identity,{})
    elif method == 'tests.state':
        reply(identity,{'counts':counts,'last':last,'favorites':favorites,'history_count':len(history)})
    elif method == 'tests.crash':
        os._exit(9)
    elif method == 'tests.ignore':
        pass
    elif method == 'settings':
        reply(identity,state)
    elif method in ['preferences.save','routing.save','ai.save','official.save','service.set','usage.save','translation.mode.save']:
        if mode == 'reject_save':
            reply(identity,error='fixture rejected save'); continue
        if method == 'preferences.save': state['preferences'] = params
        elif method == 'translation.mode.save': state['translation_mode'] = params['mode']
        elif method == 'routing.save': state['routing'] = params
        elif method == 'usage.save': state['usage'] = params
        elif method == 'service.set': state['services'][params['id']] = params['enabled']
        else:
            key = method.split('.')[0]
            old_base = state[key].get('base_url', '').strip().rstrip('/') if key == 'ai' else None
            state[key].update({name:value for name,value in params.items() if name not in ['api_key','clear_key']})
            if key == 'ai':
                state[key]['base_url'] = state[key].get('base_url', '').strip().rstrip('/')
            if params.get('api_key'): state[key]['has_api_key'] = True
            elif params.get('clear_key') or (key == 'ai' and old_base != state[key]['base_url']): state[key]['has_api_key'] = False
        reply(identity,state)
    elif method == 'service.order':
        if mode == 'reject_save':
            reply(identity,error='fixture rejected save'); continue
        order=params['order'][:]
        if mode == 'slow_order':
            def deferred_order(identity=identity,order=order):
                time.sleep(.12); state['usage']['service_order']=order; reply(identity,{'order':order})
            threading.Thread(target=deferred_order,daemon=True).start()
        else:
            state['usage']['service_order']=order; reply(identity,{'order':order})
    elif method == 'official.test':
        reply(identity,{'connected':True})
    elif method == 'shortcuts.status':
        reply(identity,{'shortcuts':shortcuts,'conflicts':{}})
    elif method == 'shortcuts.save':
        conflicts = {'input':'fixture occupied'} if params['input'] == 'Super+Q' else {}
        shortcuts = {key:('' if key in conflicts else value) for key,value in params.items()}
        reply(identity,{'shortcuts':shortcuts,'conflicts':conflicts})
    elif method in ['translate', 'translate.compare']:
        reply(identity,{'started':True})
        threading.Thread(target=translate,args=(identity,params),daemon=True).start()
    elif method in ['history.list','favorites.list']:
        rows = favorites if method == 'favorites.list' else history
        if params.get('search'): rows=[row for row in rows if params['search'].lower() in (row['text']+' '+row['result']).lower()]
        offset, limit = params.get('offset',0),params.get('limit',50)
        reply(identity,rows[offset:offset+limit])
    elif method == 'history.clear':
        history.clear(); reply(identity,{})
    elif method == 'favorite.add':
        if not any(row['text'] == params['text'] and row['result'] == params['result'] for row in favorites):
            favorites.append({**params,'id':len(favorites)+1})
        reply(identity,{})
    elif method in ['favorite.status','favorite.toggle']:
        found=next((row for row in favorites if all(row.get(k)==params.get(k) for k in ['text','result','service'])),None)
        if method=='favorite.toggle':
            if found: favorites.remove(found); found=None
            else:
                found={**params,'id':max([row['id'] for row in favorites]+[0])+1}; favorites.append(found)
        value={'id':found['id'] if found else None}
        if method=='favorite.status' and mode=='slow_status':
            def deferred(identity=identity,value=value):
                time.sleep(.2); reply(identity,value)
            threading.Thread(target=deferred,daemon=True).start()
        else: reply(identity,value)
    elif method == 'favorite.remove':
        favorites = [row for row in favorites if row['id'] != params['id']]; reply(identity,{})
    elif method == 'capture':
        if mode == 'cancel_capture': reply(identity,{'cancelled':True})
        elif mode == 'empty_selection' and params['action'] == 'selection': reply(identity,{'action':'selection','text':''})
        elif mode == 'selection_prefill' and params['action'] == 'selection': reply(identity,{'action':'selection','text':'prefilled clipboard selection','origin':'clipboard_fallback','auto_translate':False})
        elif params['action'] == 'ocr': reply(identity,{'copied':True})
        elif params['action'] == 'annotate': reply(identity,{'action':'annotate','handled':True})
        else: reply(identity,{'text':'captured fixture'})
    elif method == 'diagnostics':
        reply(identity,{'available':True,'write_failed':False,'dropped_events':0})
    else:
        reply(identity,{})
