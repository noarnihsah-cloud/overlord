"""Owner-authorized build: only NetFixCore and the version metadata change.
Pure Python standard library; no execution of PE or DLL files."""
from pathlib import Path
import hashlib,io,lzma,struct,zipfile,zlib,sys,json,datetime
VER='1.85.3'
BUILD='2612311730'
OLDVER='1.85.0'
OLD_EXE_SHA='70374537b6f97fb3a9bc0645462e6e6b9f0018e593e0ec74e76c8124c97e4f90'
OLD_DLL_SHA='c09279c08cdc672c1cee0c453585cb3ca296d56d6184b17b45975a3f71186b97'
NEW_DLL_SHA='64331e32e9775ca2b2658fbb11ebe2a3edf4ce2fcb2bfa074f12c9ae221aad87'
def sha(b):return hashlib.sha256(b).hexdigest()
def u32(b,p):return struct.unpack_from('<I',b,p)[0]
def u16(b,p):return struct.unpack_from('<H',b,p)[0]
def patch_zip_slots(raw,changes):
    """Preserve unrelated local records and central metadata; pad zip comment to original size."""
    zin=zipfile.ZipFile(io.BytesIO(raw)); infos=zin.infolist()
    assert zin.testzip() is None and not zin.comment
    assert all(not (i.flag_bits&8) for i in infos)
    out=bytearray(); offsets={}; attrs={}
    for idx,info in enumerate(infos):
        s=info.header_offset; e=infos[idx+1].header_offset if idx+1<len(infos) else zin.start_dir
        offsets[info.filename]=len(out)
        record=bytearray(raw[s:e])
        if info.filename in changes:
            data=changes[info.filename]
            comp=zlib.compressobj(9,zlib.DEFLATED,-15)
            payload=data if info.compress_type==0 else comp.compress(data)+comp.flush()
            assert info.compress_type in (0,8)
            off=30+u16(record,26)+u16(record,28)
            assert off+info.compress_size==len(record)
            attr=(zlib.crc32(data)&0xffffffff,len(payload),len(data))
            attrs[info.filename]=attr
            struct.pack_into('<III',record,14,*attr)
            record=record[:off]+payload
        out+=record
    central_start=len(out); p=zin.start_dir
    for info in infos:
        assert raw[p:p+4]==b'PK\x01\x02'
        n=46+u16(raw,p+28)+u16(raw,p+30)+u16(raw,p+32)
        record=bytearray(raw[p:p+n]);p+=n
        struct.pack_into('<I',record,42,offsets[info.filename])
        if info.filename in attrs:struct.pack_into('<III',record,16,*attrs[info.filename])
        out+=record
    assert raw[p:p+4]==b'PK\x05\x06' and len(raw)-p==22
    record=bytearray(raw[p:]);struct.pack_into('<II',record,12,len(out)-central_start,central_start)
    pad=len(raw)-len(out)-22;assert 0<=pad<=65535,pad
    struct.pack_into('<H',record,20,pad);out+=record+b'\0'*pad
    assert len(out)==len(raw)
    z=zipfile.ZipFile(io.BytesIO(out));assert z.testzip() is None
    assert z.namelist()==zin.namelist()
    for info in infos:assert z.read(info.filename)==changes.get(info.filename,zin.read(info.filename))
    return bytes(out)

def patch_installer(exe,dll):
    assert sha(exe)==OLD_EXE_SHA and sha(dll)==NEW_DLL_SHA
    # Exact original resource, identified by the embedded ZIP PK signature and list.
    # Resource slot was verified against PE CLI resource table in the input installer.
    payload_start=0x15dc4; payload_size=u32(exe,payload_start-4)
    payload=exe[payload_start:payload_start+payload_size]
    assert payload_size==13479593 and payload[:4]==b'PK\x03\x04'
    z=zipfile.ZipFile(io.BytesIO(payload))
    assert sha(lzma.decompress(z.read('f42.l')))==OLD_DLL_SHA
    comp=lzma.compress(dll,format=lzma.FORMAT_ALONE,preset=6)
    # Explicit decompressed size, supported by the original installer's decoder.
    comp=comp[:5]+struct.pack('<Q',len(dll))+comp[13:]
    assert lzma.decompress(comp)==dll
    conf=z.read('f47');assert conf==b'id=repo\r\nver=1.85.0\r\n'
    new_payload=patch_zip_slots(payload,{'f42.l':comp,'f47':conf.replace(OLDVER.encode(),VER.encode())})
    b=bytearray(exe);b[payload_start:payload_start+payload_size]=new_payload
    # Exact unique resources, length-preserving changes.
    mod_start=0xcf0c74;mod_size=u32(exe,mod_start-4)
    old_mod=exe[mod_start:mod_start+mod_size]
    assert mod_size==328 and old_mod.startswith(b'id=repo\n') and b'ver=1.85.0\n' in old_mod
    new_mod=old_mod.replace(b'ver=1.85.0\n',b'ver=1.85.3\n')
    b[mod_start:mod_start+mod_size]=new_mod
    build_start=0xcf0dc4;assert u32(exe,build_start-4)==10 and exe[build_start:build_start+10]==b'2612310045'
    b[build_start:build_start+10]=BUILD.encode()
    assert len(b)==len(exe)
    # Validate all embedded installation entries and exact preserved original bytes.
    newz=zipfile.ZipFile(io.BytesIO(b[payload_start:payload_start+payload_size]))
    for line in z.read('list.txt').decode().splitlines():
        gid,name,sources=line.split('|');assert gid=='repo'
        def unpack(q):return b''.join(lzma.decompress(q.read(s)) if s.endswith('.l') else q.read(s) for s in sources.split('+'))
        expected=dll if name.endswith('/NetFixCore.dll') else (conf.replace(OLDVER.encode(),VER.encode()) if name.endswith('/update.txt') else unpack(z))
        assert unpack(newz)==expected,name
    return bytes(b)

def patch_public_zip(raw,dll,expected_hash):
    assert sha(raw)==expected_hash
    z=zipfile.ZipFile(io.BytesIO(raw));assert z.testzip() is None
    prefix='OVERLORD_'+OLDVER+'/'
    newprefix='OVERLORD_'+VER+'/'
    assert all(i.filename.startswith(prefix) for i in z.infolist())
    plug=prefix+'BepInEx/plugins/OVERLORD/'
    assert sha(z.read(plug+'NetFixCore.dll'))==OLD_DLL_SHA
    assert 'ver='+OLDVER in z.read(plug+'update.txt').decode()
    assert z.read(plug+'OverlordUpdate.dll')[:2]==b'MZ'
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as o:
        for i in z.infolist():
            data=z.read(i.filename)
            if i.filename==plug+'NetFixCore.dll':data=dll
            elif i.filename==plug+'update.txt':data=data.replace(OLDVER.encode(),VER.encode())
            name=newprefix+i.filename[len(prefix):]
            o.writestr(name,data)
    result=out.getvalue();q=zipfile.ZipFile(io.BytesIO(result));assert q.testzip() is None
    assert len(q.namelist())==len(z.namelist())
    for i in z.infolist():
        data=z.read(i.filename)
        if i.filename==plug+'NetFixCore.dll':data=dll
        elif i.filename==plug+'update.txt':data=data.replace(OLDVER.encode(),VER.encode())
        assert q.read(newprefix+i.filename[len(prefix):])==data
    return result

if __name__=='__main__':
    exe=Path(sys.argv[1]).read_bytes();dll=Path(sys.argv[2]).read_bytes()
    result=patch_installer(exe,dll)
    target=Path(sys.argv[3]);target.write_bytes(result)
    print(target,len(result),sha(result))
