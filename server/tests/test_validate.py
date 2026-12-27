import base64
import os
import sys
import unittest
from datetime import date, timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault('MONGODB_URI', 'mongodb://database:27017/')
os.environ.setdefault('ADMIN_PWD', 'admin')
os.environ.setdefault('MANAGER_PWD', 'manager')
os.environ.setdefault('CLIENT_PWD', 'client')
os.environ.setdefault('REQUIRED_CREATE', 'name, email, company, product, machine-node, machine-sn')
os.environ.setdefault('UNIQUE_VALIDATE', 'email, machine-node, machine-sn')

from database import InvalidLicenseError, MongoDB
import main as server_main


class FakeCollection:
	def __init__(self, docs=None):
		self.docs = docs if docs is not None else []

	def find(self, query):
		return [doc for doc in self.docs if doc.get('_id') == query.get('_id')]


def makeLicense(licenseId='abc', machineSn=91080384, daysLeft=10):
	today = date.today()
	return {
		'_id': licenseId,
		'machine-sn': machineSn,
		'machine-node': 'laptop',
		'created': date.isoformat(today - timedelta(days=1)),
		'expiry': date.isoformat(today + timedelta(days=daysLeft)),
	}


def basicAuth(username, password):
	token = base64.b64encode(f'{username}:{password}'.encode()).decode()
	return {'Authorization': f'Basic {token}'}


class TestMongoDBValidate(unittest.TestCase):

	def setUp(self):
		os.environ.pop('VALIDATE_MACHINE_FIELDS', None)
		self.doc = makeLicense()
		self.expired = makeLicense('exp', daysLeft=-30)
		self.db = MongoDB()
		self.db.myCollection = FakeCollection([self.doc, self.expired])

	def test_valid_serial_matches_ignoring_type_and_whitespace(self):
		result = self.db.validate({'_id': 'abc', 'machine-sn': ' 91080384 '})
		self.assertEqual(result, self.doc)

	def test_mismatched_serial_is_rejected(self):
		with self.assertRaises(InvalidLicenseError):
			self.db.validate({'_id': 'abc', 'machine-sn': '123'})

	def test_missing_machine_field_is_rejected(self):
		with self.assertRaises(InvalidLicenseError):
			self.db.validate({'_id': 'abc'})

	def test_unknown_id_is_rejected(self):
		with self.assertRaises(InvalidLicenseError):
			self.db.validate({'_id': 'nope', 'machine-sn': '91080384'})

	def test_expired_license_is_rejected(self):
		with self.assertRaises(InvalidLicenseError):
			self.db.validate({'_id': 'exp', 'machine-sn': '91080384'})

	def test_non_dict_payload_is_rejected(self):
		with self.assertRaises(InvalidLicenseError):
			self.db.validate(['abc'])

	def test_multiple_configured_machine_fields(self):
		with patch.dict(os.environ, {'VALIDATE_MACHINE_FIELDS': 'machine-node, machine-sn'}):
			db = MongoDB()
			db.myCollection = FakeCollection([self.doc, self.expired])
			self.assertEqual(
				db.validate({'_id': 'abc', 'machine-node': 'laptop', 'machine-sn': '91080384'}),
				self.doc,
			)
			with self.assertRaises(InvalidLicenseError):
				db.validate({'_id': 'abc', 'machine-node': 'desktop', 'machine-sn': '91080384'})

	def test_invalid_machine_fields_config(self):
		with patch.dict(os.environ, {'VALIDATE_MACHINE_FIELDS': 'unknown-field'}):
			with self.assertRaisesRegex(Exception, 'VALIDATE_MACHINE_FIELDS'):
				MongoDB()

	def test_default_fallback_without_machine_sn_field(self):
		env = {
			'REQUIRED_CREATE': 'name, email',
			'UNIQUE_VALIDATE': 'email',
		}
		with patch.dict(os.environ, env):
			os.environ.pop('VALIDATE_MACHINE_FIELDS', None)
			self.assertEqual(MongoDB().validate_fields, [])


class TestValidateEndpoint(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.client = server_main.app.test_client()
		cls.auth = basicAuth('client', 'client')

	def setUp(self):
		os.environ.pop('VALIDATE_MACHINE_FIELDS', None)
		self.doc = makeLicense()
		self.expired = makeLicense('exp', daysLeft=-30)
		self.db = MongoDB()
		self.db.myCollection = FakeCollection([self.doc, self.expired])
		patcher = patch.object(server_main, 'dB', self.db)
		patcher.start()
		self.addCleanup(patcher.stop)

	def test_valid_license_returns_200_with_details(self):
		response = self.client.post(
			'/api/v1/validate',
			json={'_id': 'abc', 'machine-sn': '91080384'},
			headers=self.auth,
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.get_json()['message'], 'License is valid')
		self.assertEqual(response.get_json()['license-details'], self.doc)

	def test_all_invalid_requests_return_identical_response(self):
		invalid = [
			('wrong serial', 'POST', {'_id': 'abc', 'machine-sn': 'wrong'}, None),
			('missing serial', 'POST', {'_id': 'abc'}, None),
			('unknown id', 'POST', {'_id': 'nope', 'machine-sn': '91080384'}, None),
			('expired license', 'POST', {'_id': 'exp', 'machine-sn': '91080384'}, None),
			('empty json', 'POST', {}, None),
			('malformed json', 'POST', None, 'not-json'),
			('non-json body', 'POST', None, 'plain text'),
			('legacy GET', 'GET', None, None),
		]
		first = None
		for label, method, payload, rawBody in invalid:
			with self.subTest(case=label):
				if rawBody is not None:
					response = self.client.open(
						'/api/v1/validate', method=method, data=rawBody,
						content_type='application/json', headers=self.auth,
					)
				elif payload is not None:
					response = self.client.open(
						'/api/v1/validate', method=method, json=payload, headers=self.auth,
					)
				else:
					response = self.client.open('/api/v1/validate', method=method, headers=self.auth)
				result = (response.status_code, response.get_json())
				if first is None:
					first = result
				self.assertEqual(result, (404, {'message': 'License is not valid'}))
		self.assertEqual(first, (404, {'message': 'License is not valid'}))

	def test_unauthenticated_request_is_rejected(self):
		response = self.client.post('/api/v1/validate', json={'_id': 'abc', 'machine-sn': '91080384'})
		# Existing auth layer returns 404 for missing/unknown user and 401 for wrong password
		self.assertIn(response.status_code, (401, 404))
		self.assertNotIn('license-details', response.get_json())


if __name__ == '__main__':
	unittest.main()
