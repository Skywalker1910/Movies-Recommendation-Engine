"""Changing a password must not strand the browser that changed it."""

import unittest

from app import create_app

USER = {"firstName": "A", "lastName": "B", "email": "change@example.com",
        "password": "Password123!",
        "favoriteMovies": [862, 603, 155, 550, 13]}


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


class PasswordChangeTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app("testing").test_client()
        self.here = self.client.post("/auth/register", json=USER).json["token"]
        self.elsewhere = self.client.post("/auth/login", json=USER).json["token"]

    def _change(self, current=USER["password"]):
        return self.client.put("/user/password", headers=_auth(self.here), json={
            "currentPassword": current, "newPassword": "Another-Password1",
        })

    def test_this_device_stays_signed_in_and_other_sessions_end(self):
        response = self._change()
        self.assertEqual(response.status_code, 200)
        fresh = response.json["token"]
        self.assertEqual(self.client.get("/user/profile", headers=_auth(fresh)).status_code, 200)
        for old in (self.here, self.elsewhere):
            reply = self.client.get("/user/profile", headers=_auth(old))
            # 401 is what the web client treats as "sign in again".
            self.assertEqual(reply.status_code, 401)
            self.assertIn("error", reply.json)

    def test_a_wrong_current_password_ends_no_session(self):
        response = self._change(current="wrong")
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("token", response.json)
        for token in (self.here, self.elsewhere):
            self.assertEqual(self.client.get("/user/profile", headers=_auth(token)).status_code, 200)


if __name__ == "__main__":
    unittest.main()
