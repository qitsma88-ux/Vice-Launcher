import hashlib, tempfile, io
from pathlib import Path
from unittest.mock import patch
import updater as u
data=b'MZ'+b'test executable'
digest=hashlib.sha256(data).hexdigest()
def asset(name,size):
    return {'name':name,'browser_download_url':f'https://github.com/{u.REPO}/releases/download/v1.2.0/{name}','size':size}
release={'tag_name':'v1.2.0','assets':[asset('ViceLauncher.exe',len(data)),asset('SHA256SUMS.txt',100)],'body':'Changes'}
info=u.parse_release(release,'1.1.0')
assert info['available'] and not u.parse_release(release,'1.2.0')['available']
assert u.version_tuple('1.10.0')>u.version_tuple('1.2.0')
assert u.checksum_value((digest+'  ViceLauncher.exe\n').encode())==digest
with tempfile.TemporaryDirectory() as d:
    def response(url):
        return io.BytesIO((digest+'  ViceLauncher.exe\n').encode() if url.endswith('.txt') else data)
    with patch.object(u,'open_url',response):
        f,h=u.download(info,Path(d));assert f.read_bytes()==data and h==digest
    f.unlink()
    def corrupt(url):
        return io.BytesIO((digest+'  ViceLauncher.exe\n').encode() if url.endswith('.txt') else b'MZ'+b'x'*(len(data)-2))
    with patch.object(u,'open_url',corrupt):
        try:u.download(info,Path(d))
        except RuntimeError:pass
        else:raise AssertionError('Corrupt download accepted')
    assert not list(Path(d).iterdir())
bad={**release,'assets':[dict(asset('ViceLauncher.exe',len(data)),browser_download_url='https://example.org/attack.exe'),asset('SHA256SUMS.txt',100)]}
try:u.parse_release(bad,'1.1.0')
except RuntimeError:pass
else:raise AssertionError('Foreign release asset accepted')
print('PASS: stable version comparisons, fixed repository, SHA-256 verification and corrupt package rejection.')

manifest={"schema":1,"tag":"v1.2.0","size":len(data),"sha256":digest}
assert u.parse_manifest(manifest,"1.1.0")["asset_digest"]=="sha256:"+digest
assert not u.parse_manifest(manifest,"1.2.0")["available"]
for invalid in ({**manifest,"sha256":"bad"},{**manifest,"tag":"v../evil"},{**manifest,"size":True}):
    try:u.parse_manifest(invalid,"1.1.0")
    except (ValueError,RuntimeError):pass
    else:raise AssertionError("Invalid manifest accepted")
monitor=u.UpdateMonitor("1.1.0")
with patch.object(u,"check",return_value=u.parse_manifest(manifest,"1.1.0")) as check:
    monitor.poll_once()
    assert monitor.snapshot()["available"] and monitor.snapshot()["checkedAt"]
    assert monitor.snapshot(True)["checking"] and monitor.wake.is_set()
    assert check.call_count==1
with patch.object(u,"check",side_effect=OSError("offline")):
    monitor.poll_once()
    assert monitor.snapshot()["error"]=="offline"
monitor.close()
assert u.POLL_SECONDS==30
print("PASS: release manifest validation, cached polling, manual wake and offline state.")
