import unittest
from datetime import date
from unittest.mock import patch,MagicMock
from urllib.error import URLError
from launcher import probe
from parkflow.filters import matches_ticket,pass_status

class Review(unittest.TestCase):
    def test_expired_gui_session(self):
        from parkflow.desktop import API,SessionExpired
        api=API();api.token="expired"
        with patch.object(api.session,"request",return_value=MagicMock(ok=False,status_code=401)):
            with self.assertRaises(SessionExpired):api.call("/api/lots/1/state")
        self.assertEqual(api.token,"")

    def test_plate_formats_and_age_boundary(self):
        ticket=dict(plate="30A12345",id="AB-x",entered=100,exited=None,quoted=None)
        self.assertTrue(matches_ticket(ticket,"30a-123.45","Từ 24 giờ",86500))
        self.assertFalse(matches_ticket(ticket,"","Từ 24 giờ",86499))
        self.assertTrue(matches_ticket(ticket,"AB-x","Đang gửi",100))
        self.assertFalse(matches_ticket(ticket,"","Đã chốt phí",100))
        ticket["quoted"]=130
        self.assertTrue(matches_ticket(ticket,"","Đã chốt phí",130))
        ticket["exited"]=145
        self.assertFalse(matches_ticket(ticket,"","Từ 24 giờ",88888))

    def test_pass_boundaries(self):
        row=dict(start="2026-12-01",finish="2026-12-15")
        for d,wanted in [("2026-11-30","Chưa bắt đầu"),("2026-12-07","Còn hiệu lực"),("2026-12-08","Sắp hết hạn"),("2026-12-15","Sắp hết hạn"),("2026-12-16","Đã hết hạn")]:
            self.assertEqual(pass_status(row,date.fromisoformat(d)),wanted)

    def test_launcher_checks_installation(self):
        with patch("launcher.socket.socket"),patch("launcher.opener.open",side_effect=AssertionError("Free port needs no HTTP request")):
            self.assertEqual(probe(8766,"build"),"free")
        with patch("launcher.socket.socket") as sock,patch("launcher.opener.open",return_value=MagicMock()),patch("launcher.json.load") as read:
            sock.return_value.__enter__.return_value.bind.side_effect=OSError("Address already in use")
            read.return_value={"service":"ParkFlow","ok":True}
            self.assertEqual(probe(8766,"build"),"occupied")
            read.return_value.update(installation="build")
            self.assertEqual(probe(8766,"build"),"ready")
