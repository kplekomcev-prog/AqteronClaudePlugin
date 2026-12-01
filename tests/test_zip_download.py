import hashlib, importlib.util, io, pathlib, tempfile, unittest, zipfile
P=pathlib.Path(__file__).resolve().parents[1]/"plugins/aqteron/skills/publish-aqteron-app/scripts/zip_download.py"
spec=importlib.util.spec_from_file_location("zip_download",P)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class FakeResponse(io.BytesIO):
    status=200
    def __init__(self,data,size,sha):
        super().__init__(data); self.headers={"Content-Type":"application/zip","Content-Length":str(size),"X-Aqteron-SHA256":sha}
class FakeOpener:
    def __init__(self,response): self.response=response
    def open(self,request,timeout):
        assert request.get_method()=="GET"
        assert request.get_header("X-aqteron-download-ticket")=="A"*43
        return self.response
class TestDownload(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.out=pathlib.Path(self.temp.name)/"source.zip"
        f=io.BytesIO()
        with zipfile.ZipFile(f,"w") as z: z.writestr("source.bin",b"abcdef"*20000)
        self.data=f.getvalue();self.sha=hashlib.sha256(self.data).hexdigest()
        self.url="https://aqteron.com/api/ai/zip-transfer/source/00000000-0000-4000-8000-000000000000"
    def tearDown(self): self.temp.cleanup()
    def call(self,data=None,url=None,size=None):
        data=self.data if data is None else data
        size=len(self.data) if size is None else size
        return m.download(url or self.url,"A"*43,size,self.sha,self.out,FakeOpener(FakeResponse(data,size,self.sha)))
    def test_exact(self):
        result=self.call();self.assertEqual(self.out.read_bytes(),self.data);self.assertEqual(result["sha256"],self.sha)
    def test_changed(self):
        with self.assertRaises(ValueError): self.call(self.data[:-1]+bytes([self.data[-1]^1]))
        self.assertFalse(self.out.exists());self.assertEqual(list(self.out.parent.iterdir()),[])
    def test_truncated(self):
        with self.assertRaises(ValueError):self.call(self.data[:-1])
        self.assertFalse(self.out.exists())
    def test_wrong_origin(self):
        with self.assertRaises(ValueError):self.call(url=self.url.replace("aqteron.com","example.com"))
    def test_no_overwrite(self):
        self.out.write_bytes(b"keep")
        with self.assertRaises(ValueError):self.call()
        self.assertEqual(self.out.read_bytes(),b"keep")
    def test_redirect(self):self.assertIsNone(m.NoRedirect().redirect_request(None,None,None,None,None,None))
if __name__=="__main__":unittest.main()
