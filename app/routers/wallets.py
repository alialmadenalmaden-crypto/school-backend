import os
import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status, UploadFile, File
from app.core.audit_helper import log_admin_action
from sqlalchemy.orm import Session
from app.db.session import get_db
import uuid
import shutil
from pydantic import BaseModel

router = APIRouter()

UPLOAD_DIR = os.path.join("app", "static", "uploads", "wallets")
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/upload-logo")
async def upload_wallet_logo(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Upload wallet logo with automatic WebP conversion and PostgreSQL backup"""
    from app.core.media_helper import save_uploaded_image
    try:
        url = save_uploaded_image(
            file.file,
            db=db,
            subdir="wallets",
            prefix="wallet",
            original_filename=file.filename,
            max_width=512,
            quality=85,
            cloudinary_folder="wallets",
        )
        return {"image_url": url}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حفظ شعار المحفظة: {str(e)}"
        )


CATALOG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "wallets_catalog.json")

def load_catalog() -> List[dict]:
    if not os.path.exists(CATALOG_PATH):
        return []
    try:
        with open(CATALOG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def save_catalog(wallets: List[dict]):
    with open(CATALOG_PATH, "w", encoding="utf-8") as f:
        json.dump(wallets, f, ensure_ascii=False, indent=2)

class WalletCreate(BaseModel):
    id: Optional[str] = None
    name_ar: str
    name_en: Optional[str] = ""
    bank_name_ar: Optional[str] = ""
    primary_color: Optional[str] = "#0284C7"
    default_account_number: Optional[str] = "123456789"
    logo_asset: Optional[str] = None
    is_active: Optional[bool] = True

class WalletUpdate(BaseModel):
    name_ar: Optional[str] = None
    name_en: Optional[str] = None
    bank_name_ar: Optional[str] = None
    primary_color: Optional[str] = None
    default_account_number: Optional[str] = None
    logo_asset: Optional[str] = None
    is_active: Optional[bool] = None

@router.get("/")
def get_wallets():
    """Retrieve all available wallets in the platform"""
    return load_catalog()

@router.post("/", status_code=status.HTTP_201_CREATED)
def add_wallet(wallet_data: WalletCreate, request: Request, db: Session = Depends(get_db)):
    """Add a new wallet from Super Admin Dashboard"""
    wallets = load_catalog()
    
    # Generate id if not provided
    wallet_id = (wallet_data.id or wallet_data.name_ar.strip().lower().replace(" ", "_")).strip()
    if not wallet_id:
        wallet_id = f"wallet_{len(wallets) + 1}"
        
    # Check if id already exists
    for w in wallets:
        if w["id"] == wallet_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="رمز المحفظة أو الاسم مسجل مسبقاً!"
            )
            
    new_entry = {
        "id": wallet_id,
        "name_ar": wallet_data.name_ar.strip(),
        "name_en": (wallet_data.name_en or "").strip(),
        "bank_name_ar": (wallet_data.bank_name_ar or "").strip(),
        "primary_color": wallet_data.primary_color or "#0284C7",
        "default_account_number": wallet_data.default_account_number or "123456789",
        "logo_asset": wallet_data.logo_asset or "assets/images/wallets/cash.png",
        "is_active": True if wallet_data.is_active is None else wallet_data.is_active
    }
    wallets.append(new_entry)
    save_catalog(wallets)
    log_admin_action(
        db, request,
        category="finance",
        action_type="create",
        action_title=f"إضافة محفظة دفع إلكترونية: {new_entry['name_ar']}",
        target_type="wallet",
        target_id=wallet_id,
        target_name=new_entry["name_ar"],
        details=f"البنك: {new_entry['bank_name_ar'] or '-'}",
        always_log=True,
    )
    return new_entry

@router.put("/{wallet_id}")
def update_wallet(wallet_id: str, update_data: WalletUpdate, request: Request, db: Session = Depends(get_db)):
    """Update or toggle wallet status"""
    wallets = load_catalog()
    found = None
    for w in wallets:
        if w["id"] == wallet_id:
            found = w
            break
            
    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المحفظة المطلوبة غير موجودة!"
        )
        
    if update_data.name_ar is not None:
        found["name_ar"] = update_data.name_ar.strip()
    if update_data.name_en is not None:
        found["name_en"] = update_data.name_en.strip()
    if update_data.bank_name_ar is not None:
        found["bank_name_ar"] = update_data.bank_name_ar.strip()
    if update_data.primary_color is not None:
        found["primary_color"] = update_data.primary_color
    if update_data.default_account_number is not None:
        found["default_account_number"] = update_data.default_account_number
    if update_data.logo_asset is not None:
        found["logo_asset"] = update_data.logo_asset
    if update_data.is_active is not None:
        found["is_active"] = update_data.is_active
        
    save_catalog(wallets)
    log_admin_action(
        db, request,
        category="finance",
        action_type="update",
        action_title=f"تحديث محفظة الدفع: {found['name_ar']}",
        target_type="wallet",
        target_id=wallet_id,
        target_name=found["name_ar"],
        details=f"الحالة: {'مفعلة' if found.get('is_active') else 'معطلة'}",
        always_log=True,
    )
    return found

@router.delete("/{wallet_id}")
def delete_wallet(wallet_id: str, request: Request, db: Session = Depends(get_db)):
    """Delete a wallet"""
    wallets = load_catalog()
    removed = next((w for w in wallets if w["id"] == wallet_id), None)
    initial_len = len(wallets)
    wallets = [w for w in wallets if w["id"] != wallet_id]
    if len(wallets) == initial_len:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="المحفظة غير موجودة!"
        )
    save_catalog(wallets)
    log_admin_action(
        db, request,
        category="finance",
        action_type="delete",
        action_title=f"حذف محفظة الدفع: {removed['name_ar'] if removed else wallet_id}",
        target_type="wallet",
        target_id=wallet_id,
        target_name=removed["name_ar"] if removed else wallet_id,
        always_log=True,
    )
    return {"status": "success", "message": "تم حذف المحفظة بنجاح!"}
