import json, os, subprocess, tempfile, unittest
from pathlib import Path

PROJECT=Path(__file__).resolve().parents[1]
EXE=PROJECT/'package'/'skills'/'fauja-search'/'bin'/'fauja-search.exe'

class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/'sample'; self.root.mkdir()
        (self.root/'module.py').write_text('@trace\\nasync def read(source: str) -> str:\\n    return source\\n'.replace('\\n','\n'),encoding='utf-8')
        (self.root/'other.py').write_text('def read():\n    return 42\n',encoding='utf-8')
    def tearDown(self):
        self.tmp.cleanup()
    def run_search(self, command, field, *, native=True, extra=()):
        self.assertTrue(EXE.is_file(),'autonomous executable unavailable')
        env={k:v for k,v in os.environ.items() if not k.startswith(('FAUJA_','PYTHON'))}
        env['PATH']=str(Path(os.environ['SystemRoot'])/'System32')
        if not native: env['FAUJA_DISABLE_NATIVE']='1'
        return subprocess.run([str(EXE),'modux','--search',command,'--root',str(self.root),'--return',field,*extra],cwd=self.tmp.name,env=env,capture_output=True,encoding='utf-8',timeout=15)
    def test_exact_end_line(self):
        r=self.run_search('CHERCHER DESTINATION="module.py" CODE TYPE=FONCTION NOM="read"','LIGNE_FIN')
        self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout),3)
    def test_ambiguity_retained(self):
        r=self.run_search('CHERCHER DESTINATION="." CODE TYPE=FONCTION NOM="read"','LIGNE_FIN')
        self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(len(json.loads(r.stdout)),2)
    def test_native_regex_and_fallback(self):
        query='REGEX MOTIF="source" SOURCE DOSSIER="." RECURSIF="VRAI"'
        a=self.run_search(query,'NB_OCCURRENCES',extra=('--diagnostics',))
        b=self.run_search(query,'NB_OCCURRENCES',native=False,extra=('--diagnostics',))
        self.assertEqual(a.returncode,0,a.stderr); self.assertEqual(b.returncode,0,b.stderr)
        self.assertEqual(json.loads(a.stdout),2); self.assertEqual(a.stdout,b.stdout)
        self.assertEqual(json.loads(a.stderr)['backend'],'avx2')
        self.assertNotEqual(json.loads(b.stderr)['backend'],'avx2')
    def test_reject_outside_root(self):
        outside=Path(self.tmp.name)/'outside.py'; outside.write_text('def read(): pass\n',encoding='utf-8')
        r=self.run_search('CHERCHER DESTINATION="../outside.py" CODE TYPE=FONCTION NOM="read"','LIGNE_FIN')
        self.assertEqual(r.returncode,2); self.assertEqual(r.stdout,'')
    def test_deny_nonsearch(self):
        r=self.run_search('DISPLAY','LIGNE_FIN')
        self.assertEqual(r.returncode,2); self.assertEqual(r.stdout,'')
    def test_capabilities(self):
        self.assertTrue(EXE.is_file(),'autonomous executable unavailable')
        r=subprocess.run([str(EXE),'--search-capabilities','code'],cwd=self.tmp.name,capture_output=True,encoding='utf-8',timeout=15)
        self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout)['version'],2)

    def run_native(self, literal, field, *, file=None, root=None):
        exe=EXE.with_name('fauja-native.exe')
        self.assertTrue(exe.is_file(),'native fast-path executable unavailable')
        args=[str(exe),'--root',str(root or self.root),'--literal',literal,'--return',field]
        if file is not None: args+=['--file',file]
        return subprocess.run(args,cwd=self.tmp.name,capture_output=True,encoding='utf-8',timeout=15)
    def test_direct_native_literal_count(self):
        for field, expected in [('NB_OCCURRENCES',2),('NB_FICHIERS',1),('NB_LIGNES_CORRESPONDANTES',2),('EXISTE',True)]:
            r=self.run_native('source',field)
            self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout),expected)
    def test_direct_literal_special_characters_and_file(self):
        (self.root/'special.txt').write_text('é x.y xay x.y\nx.y\n',encoding='utf-8')
        r=self.run_native('x.y','NB_OCCURRENCES',file='special.txt')
        self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout),3)
    def test_direct_zero_and_outside(self):
        r=self.run_native('nonexistent','EXISTE')
        self.assertEqual(r.returncode,0,r.stderr); self.assertIs(json.loads(r.stdout),False)
        r=self.run_native('source','NB_OCCURRENCES',file='../outside.py')
        self.assertNotEqual(r.returncode,0); self.assertEqual(r.stdout,'')

if __name__=='__main__': unittest.main()
