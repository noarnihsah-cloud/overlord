"""Build release output from known stable repository bytes. Does not push."""
from pathlib import Path
import hashlib,json,re,sys,zipfile,io
from build_release import VER,BUILD,OLDVER,OLD_EXE_SHA,NEW_DLL_SHA,sha,patch_installer,patch_public_zip
root=Path(sys.argv[1]); dll=Path(sys.argv[2]).read_bytes()
assert sha(dll)==NEW_DLL_SHA
update=root/'update.txt'; original=update.read_text(encoding='utf-8')
rows=[line.split('|') for line in original.splitlines()]
repo=[x for x in rows if x[0]=='repo']; setup=[x for x in rows if x[0]=='setup-repo']
assert len(repo)==len(setup)==1
repo,setup=repo[0],setup[0]
assert repo[1]==OLDVER and repo[3]=='1cc8134aaa37dec3fbc3b17eb39c1efb83e95631035c0fa724f051275b072b36'
assert setup[1]=='2612310045' and setup[3]==OLD_EXE_SHA
oldzip=(root/repo[2]).read_bytes(); oldexe=(root/setup[2]).read_bytes()
assert len(oldzip)==int(repo[4]) and len(oldexe)==int(setup[4])
newzip=patch_public_zip(oldzip,dll,repo[3]); newexe=patch_installer(oldexe,dll)
assert sha(newexe)=='8c0b8c3b8d44f7d30b29927c4db6a6459d944916c0807fb6b2558e385756764b'
zpath='downloads/OVERLORD_REPO_'+VER+'.zip'; epath='downloads/OVERLORD_REPO_Setup_'+VER+'.exe'
assert not (root/zpath).exists() and not (root/epath).exists()
(root/zpath).write_bytes(newzip);(root/epath).write_bytes(newexe)
newrepo=['repo',VER,zpath,sha(newzip),str(len(newzip)),'OVERLORD_'+VER+'/BepInEx/plugins/OVERLORD/','OVERLORD_'+VER+'/']
newsetup=['setup-repo',BUILD,epath,sha(newexe),str(len(newexe)),'-','']
result=original.replace('|'.join(repo),'|'.join(newrepo),1).replace('|'.join(setup),'|'.join(newsetup),1)
assert result.count('|'.join(newrepo))==result.count('|'.join(newsetup))==1
assert [x for x in original.splitlines() if not x.startswith(('repo|','setup-repo|'))]==[x for x in result.splitlines() if not x.startswith(('repo|','setup-repo|'))]
update.write_text(result,encoding='utf-8')
page=root/'index.html';html=page.read_text(encoding='utf-8')
m=re.search(r'/\*BAKED_START\*/\s*const BAKED = (\{[\s\S]*?\});\s*/\*BAKED_END\*/',html)
assert m
data=json.loads(m.group(1));assert data['version']==OLDVER
data['version']=VER;data['build']='2026-12-31-network-recovery-1853'
entries=[x for x in data['mods'] if x.get('name')=='R.E.P.O. — OVERLORD'];assert len(entries)==1
mod=entries[0]; assert mod['url']==setup[2] and mod['manual']['url']==repo[2]
mod['url']=epath;mod['manual']['url']=zpath
mod['desc']+=' Версия 1.85.3: тестовое восстановление сети при тайм-ауте.'
mod['guide']['steps']=mod['guide']['steps'].replace('OVERLORD_REPO_Setup.exe','OVERLORD_REPO_Setup_'+VER+'.exe')
mod['guide']['check']=mod['guide']['check'].replace('OVERLORD_'+OLDVER,'OVERLORD_'+VER)
mod['guide']['note']+=' Автообновление: если включено скачивание обновлений, новая версия загрузится автоматически и активируется после перезапуска игры. F9 → Настройки → Разное → Восстановление сети. Возврат после обрыва сети возможен только при разрешении лобби.'
mod['manual']['steps']=mod['manual']['steps'].replace('OVERLORD_'+OLDVER,'OVERLORD_'+VER)
data['changelog'].insert(0,{'ver':'R.E.P.O. '+VER,'title':'Восстановление сети (тест)','text':'Одна штатная попытка вернуться в прежнее лобби после сетевого тайм-аута. Кик, бан и запрет входа не обходятся. Исправлен выход из лобби. Автообновление сохраняется: изменения включатся после перезапуска игры. Логика проверена на модели сети, в самой игре требуется проверка.'})
page.write_text(html[:m.start(1)]+json.dumps(data,ensure_ascii=False,indent=2)+html[m.end(1):],encoding='utf-8')
print('Verified release paths, versions, hashes and sizes:')
print('|'.join(newrepo));print('|'.join(newsetup))
