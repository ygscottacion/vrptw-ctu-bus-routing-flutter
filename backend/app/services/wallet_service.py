import uuid
import datetime
from typing import Optional, Union
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status

from app.models.ticket import Ticket, TicketStatus
from app.models.location import Location
from app.models.profile import Profile
from app.models.idempotency_key import IdempotencyKey
from app.schemas.ticket import TicketReserveRequest, TicketResponse
from app.api.v1.endpoints.tickets import validate_booking_deadline
from app.core.idempotency import save_idempotency_key
from app.core.config import settings
from app.services.ticket_code import generate_ticket_code


ACTIVE_BOOKING_STATUSES = (
    TicketStatus.PAID_PENDING_ROUTE,
    TicketStatus.RESERVED,
    TicketStatus.ASSIGNED,
    TicketStatus.USED,
)


def purchase_ticket(
    db: Session,
    user_id: uuid.UUID,
    ticket_in: TicketReserveRequest,
    idempotency_key: Optional[str] = None,
    request_hash: Optional[str] = None,
    endpoint: str = "/api/v1/tickets/reserve",
) -> Union[Ticket, IdempotencyKey]:
    """Create a free student ticket while retaining the existing idempotency flow."""
    validate_booking_deadline(
        ticket_in.service_date,
        enforce_cutoff=settings.TICKET_BOOKING_DEADLINE_ENABLED,
    )

    location = db.query(Location).filter(Location.id == ticket_in.pickup_location_id).first()
    if not location:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trạm đón đã chọn không tồn tại trên hệ thống.",
        )

    if settings.TICKET_ONE_PER_RUN_LIMIT_ENABLED:
        # Serialize bookings for this account so concurrent requests cannot
        # both pass the limit check after the database uniqueness index is removed.
        db.query(Profile.id).filter(Profile.id == user_id).with_for_update().one_or_none()

        existing_ticket = db.query(Ticket.id).filter(
            Ticket.user_id == user_id,
            Ticket.service_date == ticket_in.service_date,
            Ticket.session_id == ticket_in.session_id,
            Ticket.trip_type == ticket_in.trip_type,
            Ticket.status.in_(ACTIVE_BOOKING_STATUSES),
        ).first()

        if existing_ticket:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Bạn đã đặt vé cho chuyến đi trong ca/chiều này rồi.",
            )

    qr_code = generate_ticket_code(db, ticket_in.service_date, ticket_in.session_id)
    new_ticket = Ticket(
        user_id=user_id,
        route_id=None,
        service_date=ticket_in.service_date,
        session_id=ticket_in.session_id,
        trip_type=ticket_in.trip_type,
        pickup_location_id=ticket_in.pickup_location_id,
        qr_code=qr_code,
        status=TicketStatus.RESERVED,
    )
    db.add(new_ticket)
    db.flush()

    from app.services.notification_service import add_notification
    add_notification(
        db,
        user_id=user_id,
        event_key=f"ticket_booking:{new_ticket.id}",
        type="trip",
        title="Đặt vé thành công",
        body=f"Vé xe buýt ngày {ticket_in.service_date.strftime('%d/%m/%Y')} đã được đặt miễn phí.",
    )

    if idempotency_key and request_hash:
        response_schema = TicketResponse.model_validate(new_ticket)
        response_dict = response_schema.model_dump(mode="json")
        save_idempotency_key(
            db=db,
            user_id=user_id,
            endpoint=endpoint,
            key=idempotency_key,
            request_hash=request_hash,
            response_code=status.HTTP_201_CREATED,
            response_body=response_dict,
        )

    try:
        db.commit()
        db.refresh(new_ticket)
        return new_ticket
    except IntegrityError as exc:
        db.rollback()
        if idempotency_key:
            existing_idem = db.query(IdempotencyKey).filter(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.endpoint == endpoint,
                IdempotencyKey.key == idempotency_key,
            ).first()
            if existing_idem:
                return existing_idem
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bạn đã đặt vé cho chuyến đi trong ca/chiều này rồi.",
        )


def expire_ticket_after_trip(db: Session, ticket_id: uuid.UUID) -> Optional[Ticket]:
    """
    Đánh dấu vé hết hạn khi sinh viên không lên xe sau khi ca chạy kết thúc.
    """
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        return None

    if ticket.status == TicketStatus.ASSIGNED:
        ticket.status = TicketStatus.EXPIRED
        db.commit()
        db.refresh(ticket)

    return ticket
