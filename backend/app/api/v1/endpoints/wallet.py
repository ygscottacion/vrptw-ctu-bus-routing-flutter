from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api import deps
from app.models.profile import Profile
from app.models.wallet import Wallet

router = APIRouter()


class WalletBalanceResponse(BaseModel):
    balance: int


@router.get("/me", response_model=WalletBalanceResponse)
def read_my_wallet(
    db: Session = Depends(deps.get_db),
    current_profile: Profile = Depends(deps.get_current_profile),
) -> WalletBalanceResponse:
    """Return the authenticated user's wallet balance."""
    wallet = db.query(Wallet).filter(Wallet.user_id == current_profile.id).one_or_none()
    return WalletBalanceResponse(balance=wallet.balance if wallet else 0)
