from datetime import date
import re

TICKET_FILTERS=("Tất cả","Đang gửi","Từ 24 giờ","Đã chốt phí","Đã ra")
PASS_FILTERS=("Tất cả","Sắp hết hạn","Còn hiệu lực","Chưa bắt đầu","Đã hết hạn")

def matches_ticket(ticket, query, status, now):
    key=query.strip().casefold()
    normalized=re.sub(r"[.\s-]","",key)
    if key and key not in ticket["id"].casefold() and not (normalized and normalized in ticket["plate"].casefold()):
        return False
    active=ticket["exited"] is None
    return (status=="Tất cả" or status=="Đang gửi" and active
            or status=="Từ 24 giờ" and active and now-ticket["entered"]>=86400
            or status=="Đã chốt phí" and active and ticket["quoted"] is not None
            or status=="Đã ra" and not active)

def pass_status(row,day):
    if day<date.fromisoformat(row["start"]):return "Chưa bắt đầu"
    days=(date.fromisoformat(row["finish"])-day).days
    if days<0:return "Đã hết hạn"
    return "Sắp hết hạn" if days<=7 else "Còn hiệu lực"
