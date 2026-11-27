"""Small opt-in Windows integrations. No keyboard hooks or game injection."""
import ctypes
import os
from pathlib import Path
import struct
import sys
import threading
import time
import json


def shortcut(value):
    parts=value.upper().replace('CONTROL','CTRL').split('+')
    modifiers=0x4000
    for part in parts[:-1]:
        if part not in {'CTRL','ALT','SHIFT','WIN'}:raise ValueError('Use Ctrl, Alt, Shift or Win modifiers.')
        modifiers|={'ALT':1,'CTRL':2,'SHIFT':4,'WIN':8}[part]
    key=parts[-1]
    if key.startswith('F') and key[1:].isdigit() and 1<=int(key[1:])<=24:code=0x70+int(key[1:])-1
    elif len(key)==1 and key.isascii() and key.isalnum():code=ord(key)
    else:raise ValueError('Use a letter, digit or F1–F24 key.')
    if modifiers==0x4000:raise ValueError('Global shortcuts need a modifier key.')
    return modifiers,code


def exclude_capture(widget):
    if os.name!='nt':return False
    api=ctypes.windll.user32.SetWindowDisplayAffinity
    api.argtypes=[ctypes.c_void_p,ctypes.c_uint];api.restype=ctypes.c_int
    return bool(api(int(widget.winId()),0x11))


def startup(enabled):
    if os.name!='nt':return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as key:
        if enabled:
            if getattr(sys,'frozen',False):command='"'+sys.executable+'" --background'
            else:command='"'+sys.executable+'" "'+str(Path(__file__).resolve().parents[1]/'launch.py')+'" --background'
            winreg.SetValueEx(key,'SIGNAL',0,winreg.REG_SZ,command)
        else:
            try:winreg.DeleteValue(key,'SIGNAL')
            except FileNotFoundError:pass


class DiscordPresence:
    """Optional local Discord RPC, with public application ID; no account credentials."""
    def __init__(self):
        self.pipe=None;self.identity='';self.since=int(time.time());self.last=''
        self._lock=threading.Lock();self._closing=threading.Event()

    def close(self):
        self._closing.set()
        # Never wait for a named-pipe read on the UI thread. The updater closes
        # its own pipe on return if an RPC is already in progress.
        if self._lock.acquire(blocking=False):
            try:self._disconnect()
            finally:self._lock.release()

    def _disconnect(self):
        if self.pipe:
            try:self.pipe.close()
            except OSError:pass
        self.pipe=None;self.last=''

    def update(self, options, state, game=''):
        try:
            with self._lock:
                if not self._closing.is_set():self._update(options,state,game)
        finally:
            if self._closing.is_set():self.close()

    def _update(self, options, state, game):
        if not options.get('discord_enabled') or not options.get('discord_app_id','').isdigit() or (game and not options.get('discord_game')):
            self._disconnect();return
        try:
            identity=options['discord_app_id']
            if self.identity!=identity:self._disconnect()
            if self.pipe is None:
                for index in range(10):
                    try:
                        self.pipe=open(r'\\?\pipe\discord-ipc-'+str(index),'r+b',buffering=0);break
                    except OSError:continue
                if self.pipe is None:return
                self.identity=identity
                self.send(0,{'v':1,'client_id':identity})
            if self._closing.is_set():return
            activity={'details':state,'state':game or 'SIGNAL'}
            if options.get('discord_elapsed'):activity['timestamps']={'start':self.since}
            value=json.dumps(activity)
            if value==self.last:return
            self.send(1,{'cmd':'SET_ACTIVITY','args':{'pid':os.getpid(),'activity':activity},'nonce':str(time.time_ns())})
            self.last=value
        except (OSError,ValueError):self._disconnect()

    def send(self,opcode,value):
        payload=json.dumps(value).encode('utf-8')
        self.pipe.write(struct.pack('<II',opcode,len(payload))+payload)
        header=self.pipe.read(8)
        if len(header)!=8:raise OSError('Discord disconnected.')
        response_code,size=struct.unpack('<II',header)
        if size>1024*1024:raise OSError('Invalid Discord response.')
        response=json.loads(self.pipe.read(size))
        if response_code==2 or response.get('evt')=='ERROR':raise OSError('Discord rejected the application activity.')
