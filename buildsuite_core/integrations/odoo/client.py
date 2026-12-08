# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Minimal Odoo JSON-RPC client.

Odoo answers HTTP 200 even when a call fails, with the failure in an `error` object, so
every response body is checked. The API key travels in each request body and is never
included in an exception message or log line raised from here.

Only read methods are retried on network errors. Writes are never retried here: the sync
engine's outbox retries them later, after first searching Odoo for a record it may already
have created.
"""

import requests

READ_METHODS = frozenset({"search", "search_read", "search_count", "read", "fields_get", "name_search"})
NETWORK_RETRIES = 2


class OdooError(Exception):
	"""Odoo answered with a JSON-RPC error (access, validation, missing record...)."""

	def __init__(self, message, odoo_type=None):
		super().__init__(message)
		self.odoo_type = odoo_type


class OdooAuthError(OdooError):
	pass


class OdooConnectionError(OdooError):
	"""The server could not be reached or returned something that is not JSON-RPC."""


class OdooClient:
	def __init__(self, url, database, login, api_key, timeout=30, session=None):
		if not (url and database and login and api_key):
			raise OdooAuthError("Odoo URL, database, login and API key are all required")
		url = url.rstrip("/")
		self.endpoint = url if url.endswith("/jsonrpc") else f"{url}/jsonrpc"
		self.database = database
		self.login = login
		self._api_key = api_key
		self.timeout = timeout
		self.session = session or requests.Session()
		self._uid = None
		self._request_id = 0

	# --- transport --------------------------------------------------------
	def _call(self, service, method, args, retry=False):
		self._request_id += 1
		payload = {
			"jsonrpc": "2.0",
			"method": "call",
			"id": self._request_id,
			"params": {"service": service, "method": method, "args": args},
		}
		attempts = 1 + (NETWORK_RETRIES if retry else 0)
		for attempt in range(attempts):
			try:
				response = self.session.post(self.endpoint, json=payload, timeout=self.timeout)
				response.raise_for_status()
				body = response.json()
				break
			except (requests.ConnectionError, requests.Timeout) as e:
				if attempt + 1 < attempts:
					continue
				raise OdooConnectionError(f"Could not reach Odoo at {self.endpoint}: {type(e).__name__}")
			except requests.HTTPError as e:
				raise OdooConnectionError(f"Odoo returned HTTP {e.response.status_code}")
			except ValueError:
				raise OdooConnectionError("Odoo returned a response that is not JSON")

		if not isinstance(body, dict):
			raise OdooConnectionError("Odoo returned an unexpected JSON-RPC response")
		if body.get("error"):
			error = body["error"]
			data = error.get("data") or {}
			message = data.get("message") or error.get("message") or "Unknown Odoo error"
			raise OdooError(message, odoo_type=data.get("name"))
		return body.get("result")

	# --- session ----------------------------------------------------------
	def version(self):
		return self._call("common", "version", [], retry=True)

	@property
	def uid(self):
		if self._uid is None:
			self.authenticate()
		return self._uid

	def authenticate(self):
		uid = self._call("common", "authenticate", [self.database, self.login, self._api_key, {}], retry=True)
		if not uid:
			raise OdooAuthError("Odoo rejected the login or API key")
		self._uid = uid
		return uid

	def execute(self, model, method, *args, **kwargs):
		return self._call(
			"object",
			"execute_kw",
			[self.database, self.uid, self._api_key, model, method, list(args), kwargs],
			retry=method in READ_METHODS,
		)

	# --- helpers ----------------------------------------------------------
	def search(self, model, domain, limit=None, include_archived=False):
		kwargs = {"order": "id asc"}
		if limit:
			kwargs["limit"] = limit
		if include_archived:
			kwargs["context"] = {"active_test": False}
		return self.execute(model, "search", domain, **kwargs)

	def search_read(self, model, domain, fields, limit=None, include_archived=False):
		kwargs = {"fields": fields, "order": "id asc"}
		if limit:
			kwargs["limit"] = limit
		if include_archived:
			kwargs["context"] = {"active_test": False}
		return self.execute(model, "search_read", domain, **kwargs)

	def read(self, model, record_id, fields):
		rows = self.execute(model, "read", [record_id], fields=fields)
		return rows[0] if rows else None

	def create(self, model, values, context=None):
		kwargs = {"context": context} if context else {}
		return self.execute(model, "create", values, **kwargs)

	def write(self, model, record_id, values):
		return self.execute(model, "write", [record_id], values)

	def call(self, model, method, record_ids, context=None):
		kwargs = {"context": context} if context else {}
		return self.execute(model, method, list(record_ids), **kwargs)

	def fields(self, model):
		return self.execute(model, "fields_get", attributes=["type", "relation"])
