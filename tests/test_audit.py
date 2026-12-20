import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from cr_cr_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Costa Rica Cedula de Residencia', 'Costa Rican Cedula de Residencia', 'Cedula de Residencia', 'Costa Rica DIMEX', 'DIMEX', 'CR DIMEX'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate CR', 'We validate a number', 'Costa Rica DIMEX support'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate CR DIMEX\n```\n~~~\ncheck Costa Rica DIMEX\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.cr.cr\nstdnum.cr.cr.validate(x)', 'import stdnum.cr.cr as c\nc.is_valid(x)', 'from stdnum.cr import cr\ncr.validate(x)', 'from stdnum.cr import cr as c\nc.validate(x)', 'from stdnum.cr.cr import validate as v\nv(x)', 'validate_cr_cr(x)', 'is_valid_cr_cr(x)', 'check_cr_cr(x)', 'verify_cr_cr(x)', 'validate_dimex(x)', 'validate_costa_rica_dimex(x)', 'validate_cedula_de_residencia(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.cr.cr import validate\nvalidate = other\nvalidate(x)', 'from stdnum.cr import cr as c\nc = other\nc.validate(x)', 'import stdnum.cr.cpj\nstdnum.cr.cpj.validate(x)', 'import stdnum.cr.cpf as c\nc.validate(x)', 'import stdnum.br.cpf as c\nc.validate(x)', 'from stdnum.cr.cpj import validate as validate_cr_cr\nvalidate_cr_cr(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Costa Rica DIMEX.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.cr.cr import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'cr_cr_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-cr-cr-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Costa Rica DIMEX.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.cr.cr import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-cr-cr-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check CR DIMEX.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'cr_cr_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.cr import cr as m
        for name in ('validate', 'is_valid', 'compact', 'format'):
            self.assertTrue(callable(getattr(m, name)))
        for name in ('calc_check_digit', 'calc_check_digits', 'checksum', 'info', 'split', 'mask'):
            self.assertFalse(hasattr(m, name))

    def test_valid_compact_and_format(self):
        from stdnum.cr import cr as m
        cases = {'155812994816': '155812994816', '15581299481': '15581299481', '1-558-12994816': '155812994816', ' 1558 1299 4816 ': '155812994816', '155812994816\n': '155812994816'}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(m.validate(value), expected)
                self.assertTrue(m.is_valid(value))
        for value, expected in (('abc', 'ABC'), ('', ''), ('a b-c', 'ABC'), ('a–b—c', 'ABC'), ('12/3', '12/3'), ('12_3', '12_3'), ('12=3', '12=3'), ('12.3', '12.3'), ('12\\3', '12\\3')):
            self.assertEqual(m.compact(value), expected)
        for value, expected in (('122200569906', '122200569906'), ('1-222-00569906', '122200569906'), ('abc', 'ABC'), ('', '')):
            self.assertEqual(m.format(value), expected)

    def test_errors(self):
        from stdnum.cr import cr as m
        from stdnum.exceptions import InvalidComponent, InvalidFormat, InvalidLength
        cases = ((InvalidComponent, ('30123456789', '255812994816')), (InvalidFormat, ('15581299481A',)), (InvalidLength, ('', '12345678', '1234567890123', '1558/12994816', '1558_12994816', '1558.12994816')))
        for exc, values in cases:
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(exc):
                        m.validate(value)
                    self.assertFalse(m.is_valid(value))
