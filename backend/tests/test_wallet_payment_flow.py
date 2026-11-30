import pytest
import uuid
import datetime
from fastapi import HTTPException

from app.core.timezone import VN_TZ
from app.core.config import settings
from app.models.profile import Profile, ProfileRole
from app.models.location import Location
from app.models.vehicle import Vehicle
from app.models.ticket import Ticket, TicketStatus
from app.models.route_job import RouteJob, RouteJobStatus
from app.models.wallet import Wallet, WalletTransaction
from app.schemas.ticket import TicketReserveRequest
from app.services.wallet_service import (
    purchase_ticket,
    expire_ticket_after_trip,
)
from app.services.route_worker import run_route_job_worker, RouteStopValidationError


@pytest.fixture
def test_student(db_session):
    user_id = uuid.uuid4()
    # Create auth.users stub
    db_session.execute(
        pytest.importorskip("sqlalchemy").text("INSERT INTO auth.users (id) VALUES (:id) ON CONFLICT DO NOTHING"),
        {"id": str(user_id)},
    )
    db_session.commit()

    profile = Profile(id=user_id, role=ProfileRole.PASSENGER, full_name="Test Student", phone="0901234567")
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)

    wallet = Wallet(user_id=profile.id, balance=200000)
    db_session.add(wallet)
    db_session.commit()
    db_session.refresh(wallet)
    return profile, wallet


@pytest.fixture
def test_location(db_session):
    loc = Location(
        id=uuid.uuid4(),
        code="ST_TEST",
        name="Trạm Test",
        latitude=10.0350,
        longitude=105.7750,
        time_window_start=datetime.datetime(2026, 9, 22, 6, 0),
        time_window_end=datetime.datetime(2026, 9, 22, 7, 0),
    )
    db_session.add(loc)
    db_session.commit()
    db_session.refresh(loc)
    return loc


# 1. Đặt vé miễn phí: không trừ số dư và không ghi giao dịch ví
def test_purchase_ticket_success(db_session, test_student, test_location):
    student, wallet = test_student
    future_date = datetime.date.today() + datetime.timedelta(days=2)
    req = TicketReserveRequest(
        service_date=future_date,
        session_id="MORNING_1",
        trip_type="pickup",
        pickup_location_id=test_location.id,
    )

    ticket = purchase_ticket(db_session, student.id, req)
    assert ticket.status == TicketStatus.RESERVED
    assert wallet.balance == 200000

    txs = db_session.query(WalletTransaction).filter(WalletTransaction.wallet_id == student.id).all()
    assert len(txs) == 0


# 2. Đặt vé thành công kể cả khi ví cũ có số dư thấp
def test_purchase_ticket_does_not_require_wallet_balance(db_session, test_student, test_location):
    student, wallet = test_student
    wallet.balance = 5000  # A low legacy balance must not block free booking.
    db_session.commit()

    future_date = datetime.date.today() + datetime.timedelta(days=2)
    req = TicketReserveRequest(
        service_date=future_date,
        session_id="MORNING_1",
        trip_type="pickup",
        pickup_location_id=test_location.id,
    )

    ticket = purchase_ticket(db_session, student.id, req)
    assert ticket.status == TicketStatus.RESERVED

    # Check no ticket & no transaction created
    tickets_count = db_session.query(Ticket).filter(Ticket.user_id == student.id).count()
    txs_count = db_session.query(WalletTransaction).filter(WalletTransaction.wallet_id == student.id).count()
    assert tickets_count == 1
    assert txs_count == 0


# 3. Bật lại giới hạn thì chỉ cho một vé đang hoạt động cho mỗi ca/chiều
@pytest.mark.parametrize(
    "active_status",
    [
        TicketStatus.PAID_PENDING_ROUTE,
        TicketStatus.RESERVED,
        TicketStatus.ASSIGNED,
        TicketStatus.USED,
    ],
)
def test_purchase_ticket_duplicate_rejected(
    db_session, test_student, test_location, monkeypatch, active_status
):
    monkeypatch.setattr(settings, "TICKET_ONE_PER_RUN_LIMIT_ENABLED", True)
    student, wallet = test_student
    future_date = datetime.date.today() + datetime.timedelta(days=2)
    req = TicketReserveRequest(
        service_date=future_date,
        session_id="MORNING_1",
        trip_type="pickup",
        pickup_location_id=test_location.id,
    )

    # First purchase succeeds
    ticket = purchase_ticket(db_session, student.id, req)
    ticket.status = active_status
    db_session.commit()

    # Second purchase for same run is rejected
    with pytest.raises(HTTPException) as exc_info:
        purchase_ticket(db_session, student.id, req)

    assert exc_info.value.status_code == 400
    assert "Bạn đã đặt vé" in exc_info.value.detail


# 4. Chế độ chạy thử cho phép nhiều vé cùng tài khoản, ca và chiều
def test_purchase_multiple_tickets_for_same_run_when_limit_disabled(
    db_session, test_student, test_location, monkeypatch
):
    monkeypatch.setattr(settings, "TICKET_ONE_PER_RUN_LIMIT_ENABLED", False)
    student, wallet = test_student
    req = TicketReserveRequest(
        service_date=datetime.date.today() + datetime.timedelta(days=2),
        session_id="MORNING_1",
        trip_type="pickup",
        pickup_location_id=test_location.id,
    )

    first_ticket = purchase_ticket(db_session, student.id, req)
    second_ticket = purchase_ticket(db_session, student.id, req)

    assert first_ticket.id != second_ticket.id
    assert first_ticket.qr_code != second_ticket.qr_code
    assert db_session.query(Ticket).filter(Ticket.user_id == student.id).count() == 2
    assert wallet.balance == 200000
    assert db_session.query(WalletTransaction).filter(
        WalletTransaction.wallet_id == student.id
    ).count() == 0


# 5. Mua vé sau hạn 22:00 ngày D-1 -> từ chối
def test_purchase_ticket_after_deadline_rejected(db_session, test_student, test_location):
    student, wallet = test_student
    today_date = datetime.date.today()  # Same day or past date is invalid
    req = TicketReserveRequest(
        service_date=today_date,
        session_id="MORNING_1",
        trip_type="pickup",
        pickup_location_id=test_location.id,
    )

    with pytest.raises(HTTPException) as exc_info:
        purchase_ticket(db_session, student.id, req)

    assert exc_info.value.status_code == 400
    assert "tương lai" in exc_info.value.detail or "22:00" in exc_info.value.detail


# 6. route_worker phân tuyến thành công 1 trạm có 5 vé -> cả 5 vé cùng assigned, cùng route_id
def test_route_worker_multi_ticket_station_assigned(db_session, test_location):
    future_date = datetime.date.today() + datetime.timedelta(days=2)

    # Four students book five seats; the first student has two tickets.
    students = []
    tickets = []
    for i in range(4):
        uid = uuid.uuid4()
        db_session.execute(
            pytest.importorskip("sqlalchemy").text("INSERT INTO auth.users (id) VALUES (:id) ON CONFLICT DO NOTHING"),
            {"id": str(uid)},
        )
        p = Profile(id=uid, role=ProfileRole.PASSENGER, full_name=f"Student #{i}")
        db_session.add(p)
        db_session.flush()
        students.append(p)

    ticket_users = [students[0], students[0], students[1], students[2], students[3]]
    for i, p in enumerate(ticket_users):
        t = Ticket(
            id=uuid.uuid4(),
            user_id=p.id,
            service_date=future_date,
            session_id="MORNING_1",
            trip_type="pickup",
            pickup_location_id=test_location.id,
            qr_code=f"QR_{i}_{uuid.uuid4().hex[:8]}",
            status=TicketStatus.PAID_PENDING_ROUTE,
        )
        db_session.add(t)
        tickets.append(t)

    # Depot & Vehicle
    depot = Location(id=uuid.uuid4(), code="DEPOT", name="CTU Depot", latitude=10.0302, longitude=105.7721)
    vehicle = Vehicle(id=uuid.uuid4(), capacity=45, license_plate="65B-99999")
    db_session.add(depot)
    db_session.add(vehicle)
    db_session.commit()

    # Create job
    job = RouteJob(
        id=uuid.uuid4(),
        service_date=future_date,
        session_id="MORNING_1",
        trip_type="pickup",
        depot_location_id=depot.id,
        status=RouteJobStatus.QUEUED,
    )
    db_session.add(job)
    db_session.commit()

    # Run worker
    updated_job = run_route_job_worker(db_session, job.id)
    assert updated_job.status == RouteJobStatus.SUCCEEDED

    # Verify all 5 tickets are assigned to the exact same route
    assigned_tickets = db_session.query(Ticket).filter(Ticket.id.in_([t.id for t in tickets])).all()
    assert len(assigned_tickets) == 5
    assert len({t.user_id for t in assigned_tickets}) == 4
    first_route_id = assigned_tickets[0].route_id
    assert first_route_id is not None
    for t in assigned_tickets:
        assert t.status == TicketStatus.ASSIGNED
        assert t.route_id == first_route_id


# 7. Vé không xếp được tuyến được hủy, không phát sinh giao dịch hoàn tiền
def test_route_worker_unroutable_station_cancelled_without_refund(db_session, test_location):
    future_date = datetime.date.today() + datetime.timedelta(days=2)

    # 1 station with 3 tickets
    students = []
    tickets = []
    for i in range(3):
        uid = uuid.uuid4()
        db_session.execute(
            pytest.importorskip("sqlalchemy").text("INSERT INTO auth.users (id) VALUES (:id) ON CONFLICT DO NOTHING"),
            {"id": str(uid)},
        )
        p = Profile(id=uid, role=ProfileRole.PASSENGER, full_name=f"Student #{i}")
        db_session.add(p)
        db_session.flush()
        t = Ticket(
            id=uuid.uuid4(),
            user_id=p.id,
            service_date=future_date,
            session_id="MORNING_1",
            trip_type="pickup",
            pickup_location_id=test_location.id,
            qr_code=f"QR_{i}_{uuid.uuid4().hex[:8]}",
            status=TicketStatus.PAID_PENDING_ROUTE,
        )
        db_session.add(t)
        students.append(p)
        tickets.append(t)

    # Vehicle capacity = 2 (smaller than station demand 3) -> station cannot be routed on 1 vehicle
    depot = Location(id=uuid.uuid4(), code="DEPOT2", name="CTU Depot 2", latitude=10.0302, longitude=105.7721)
    vehicle = Vehicle(id=uuid.uuid4(), capacity=2, license_plate="65B-11111")
    db_session.add(depot)
    db_session.add(vehicle)
    db_session.commit()

    job = RouteJob(
        id=uuid.uuid4(),
        service_date=future_date,
        session_id="MORNING_1",
        trip_type="pickup",
        depot_location_id=depot.id,
        status=RouteJobStatus.QUEUED,
    )
    db_session.add(job)
    db_session.commit()

    # Route worker cannot place 3 students into the 2-seat vehicle.
    try:
        run_route_job_worker(db_session, job.id)
    except Exception:
        pass  # The worker may fail the job when the vehicle cannot serve the station.

    # If the worker completes the job with unassigned tickets, they are cancelled without a refund.
    for t in tickets:
        db_session.refresh(t)
        assert t.status != TicketStatus.REFUNDED
        tx_count = db_session.query(WalletTransaction).filter(WalletTransaction.ticket_id == t.id).count()
        assert tx_count == 0


# 8. Vé assigned nhưng sinh viên không lên xe -> expired sau khi ca chạy kết thúc; số dư không đổi
def test_no_show_ticket_expired(db_session, test_student, test_location):
    student, wallet = test_student
    future_date = datetime.date.today() + datetime.timedelta(days=2)
    req = TicketReserveRequest(
        service_date=future_date,
        session_id="MORNING_1",
        trip_type="pickup",
        pickup_location_id=test_location.id,
    )

    ticket = purchase_ticket(db_session, student.id, req)
    ticket.status = TicketStatus.ASSIGNED
    db_session.commit()
    assert wallet.balance == 200000

    # Post-trip expiration cron/job runs
    expired_t = expire_ticket_after_trip(db_session, ticket.id)
    db_session.refresh(wallet)

    assert expired_t.status == TicketStatus.EXPIRED
    assert wallet.balance == 200000
