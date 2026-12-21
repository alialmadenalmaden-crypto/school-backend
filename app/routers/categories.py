import uuid
import os
import shutil
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.tables import Category, Course, CourseProgram
from app.core.cloudinary_config import upload_image_to_cloudinary

router = APIRouter()

UPLOAD_DIR = os.path.join("app", "static", "uploads", "categories")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# --- Pydantic Schemas ---
class CategoryBase(BaseModel):
    name_ar: str
    name_en: str
    icon: Optional[str] = "grid_view_rounded"
    image_url: Optional[str] = None
    color: Optional[str] = "#2563EB"
    template_type: Optional[str] = "institutes_list"
    subcategories: Optional[str] = None

class CategoryCreate(CategoryBase):
    pass

class CategoryUpdate(BaseModel):
    name_ar: Optional[str] = None
    name_en: Optional[str] = None
    icon: Optional[str] = None
    image_url: Optional[str] = None
    color: Optional[str] = None
    template_type: Optional[str] = None
    subcategories: Optional[str] = None

# --- Upload Image Endpoint ---
@router.post("/upload-image")
async def upload_category_image(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Upload icon/image file for category with automatic WebP conversion and DB backup"""
    from app.core.media_helper import save_uploaded_image
    try:
        url = save_uploaded_image(
            file.file,
            db=db,
            subdir="categories",
            prefix="cat",
            original_filename=file.filename,
            max_width=800,
            quality=85,
            cloudinary_folder="categories",
        )
        return {"image_url": url, "url": url}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"فشل حفظ صورة القسم: {str(e)}"
        )

# --- Endpoints ---

@router.get("/")
def get_categories(db: Session = Depends(get_db)):
    """Fetch all educational categories for mobile & desktop"""
    try:
        from sqlalchemy import text
        db.execute(text("ALTER TABLE categories ADD COLUMN IF NOT EXISTS subcategories TEXT;"))
        db.commit()
    except Exception:
        db.rollback()

    categories = db.query(Category).order_by(Category.created_at.asc()).all()
    
    # If empty, seed default standard categories
    if not categories:
        defaults = [
            {"name_ar": "اللغات والترجمة", "name_en": "languages", "icon": "translate_rounded"},
            {"name_ar": "الحاسوب والتقنية", "name_en": "computer", "icon": "computer_rounded"},
            {"name_ar": "دورات التقوية", "name_en": "support", "icon": "auto_awesome_rounded"},
            {"name_ar": "العلوم الطبية والتمريض", "name_en": "medical", "icon": "medical_services_rounded"},
            {"name_ar": "المعاهد المهنية والفنية", "name_en": "vocational", "icon": "engineering_rounded"},
        ]
        for d in defaults:
            db.add(Category(
                id=uuid.uuid4(),
                name_ar=d["name_ar"],
                name_en=d["name_en"],
                icon=d["icon"],
                image_url=None,
                created_at=datetime.utcnow()
            ))
        try:
            db.commit()
            categories = db.query(Category).order_by(Category.created_at.asc()).all()
        except Exception:
            db.rollback()

    return [
        {
            "id": str(c.id),
            "name_ar": c.name_ar,
            "name_en": c.name_en,
            "icon": c.icon or "grid_view_rounded",
            "image_url": getattr(c, "image_url", None) or "",
            "color": getattr(c, "color", None) or "#2563EB",
            "template_type": getattr(c, "template_type", None) or (
                "languages" if (c.name_en == "languages" or "لغات" in (c.name_ar or ""))
                else "support_stages" if (c.name_en == "support" or "تقوي" in (c.name_ar or ""))
                else "institutes_list"
            ),
            "subcategories": getattr(c, "subcategories", None) or "",
            "created_at": c.created_at.isoformat() if c.created_at else ""
        }
        for c in categories
    ]

@router.post("/", status_code=status.HTTP_201_CREATED)
def create_category(cat: CategoryCreate, request: Request, db: Session = Depends(get_db)):
    from app.core.audit_helper import log_admin_action
    """Add a new educational category from Super Admin Desktop"""
    try:
        from sqlalchemy import text
        db.execute(text("ALTER TABLE categories ADD COLUMN IF NOT EXISTS subcategories TEXT;"))
        db.commit()
    except Exception:
        db.rollback()

    existing = db.query(Category).filter(Category.name_en == cat.name_en.strip().lower()).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail="المعرف الإنجليزي (Slug) لهذا القسم موجود بالفعل!"
        )

    template_val = cat.template_type.strip().lower() if cat.template_type else None
    if not template_val:
        if cat.name_en.strip().lower() == "languages" or "لغات" in cat.name_ar:
            template_val = "languages"
        elif cat.name_en.strip().lower() == "support" or "تقوي" in cat.name_ar:
            template_val = "support_stages"
        else:
            template_val = "institutes_list"

    new_cat = Category(
        id=uuid.uuid4(),
        name_ar=cat.name_ar.strip(),
        name_en=cat.name_en.strip().lower(),
        icon=cat.icon or "grid_view_rounded",
        image_url=cat.image_url.strip() if cat.image_url else None,
        color=cat.color.strip() if cat.color else "#2563EB",
        template_type=template_val,
        subcategories=cat.subcategories.strip() if cat.subcategories else None,
        created_at=datetime.utcnow()
    )
    db.add(new_cat)
    try:
        db.commit()
        db.refresh(new_cat)
        log_admin_action(
            db, request,
            category="settings",
            action_type="create",
            action_title=f"إضافة قسم تعليمي جديد: {new_cat.name_ar}",
            target_type="category",
            target_id=str(new_cat.id),
            target_name=new_cat.name_ar,
            always_log=True,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل إضافة القسم: {str(e)}")

    return {
        "status": "success",
        "message": f"تمت إضافة قسم '{new_cat.name_ar}' بنجاح!",
        "category": {
            "id": str(new_cat.id),
            "name_ar": new_cat.name_ar,
            "name_en": new_cat.name_en,
            "icon": new_cat.icon,
            "image_url": new_cat.image_url or "",
            "color": getattr(new_cat, "color", "#2563EB") or "#2563EB",
            "template_type": getattr(new_cat, "template_type", "institutes_list") or "institutes_list",
            "subcategories": getattr(new_cat, "subcategories", None) or ""
        }
    }

@router.put("/{category_id}")
def update_category(category_id: str, cat_update: CategoryUpdate, request: Request, db: Session = Depends(get_db)):
    from app.core.audit_helper import log_admin_action
    """Update educational category details"""
    try:
        from sqlalchemy import text
        db.execute(text("ALTER TABLE categories ADD COLUMN IF NOT EXISTS subcategories TEXT;"))
        db.commit()
    except Exception:
        db.rollback()

    try:
        cat_uuid = uuid.UUID(category_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف القسم غير صالح!")

    cat = db.query(Category).filter(Category.id == cat_uuid).first()
    if not cat:
        raise HTTPException(status_code=404, detail="القسم غير موجود!")

    if cat_update.name_ar is not None:
        cat.name_ar = cat_update.name_ar.strip()
    if cat_update.name_en is not None:
        cat.name_en = cat_update.name_en.strip().lower()
    if cat_update.icon is not None:
        cat.icon = cat_update.icon.strip()
    if cat_update.image_url is not None:
        cat.image_url = cat_update.image_url.strip() if cat_update.image_url else None
    if cat_update.color is not None:
        cat.color = cat_update.color.strip() if cat_update.color else "#2563EB"
    if cat_update.template_type is not None:
        cat.template_type = cat_update.template_type.strip().lower()
    if cat_update.subcategories is not None:
        cat.subcategories = cat_update.subcategories.strip() if cat_update.subcategories else None

    try:
        db.commit()
        db.refresh(cat)
        log_admin_action(
            db, request,
            category="settings",
            action_type="update",
            action_title=f"تحديث القسم التعليمي: {cat.name_ar}",
            target_type="category",
            target_id=str(cat.id),
            target_name=cat.name_ar,
            always_log=True,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل تحديث القسم: {str(e)}")

    return {
        "status": "success",
        "message": f"تم تحديث قسم '{cat.name_ar}' بنجاح!",
        "category": {
            "id": str(cat.id),
            "name_ar": cat.name_ar,
            "name_en": cat.name_en,
            "icon": cat.icon,
            "image_url": cat.image_url or "",
            "color": getattr(cat, "color", "#2563EB") or "#2563EB",
            "template_type": getattr(cat, "template_type", "institutes_list") or "institutes_list",
            "subcategories": getattr(cat, "subcategories", None) or ""
        }
    }

@router.delete("/{category_id}")
def delete_category(category_id: str, request: Request, db: Session = Depends(get_db)):
    from app.core.audit_helper import log_admin_action
    """Delete an educational category"""
    try:
        cat_uuid = uuid.UUID(category_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="معرف القسم غير صالح!")

    cat = db.query(Category).filter(Category.id == cat_uuid).first()
    if not cat:
        raise HTTPException(status_code=404, detail="القسم غير موجود!")

    try:
        # Cascade delete related courses & programs to prevent foreign key errors
        db.query(Course).filter(Course.category_id == cat_uuid).delete(synchronize_session=False)
        db.query(CourseProgram).filter(CourseProgram.category_id == cat_uuid).delete(synchronize_session=False)
        cat_name = cat.name_ar
        cat_uid = str(cat.id)
        db.delete(cat)
        db.commit()
        log_admin_action(
            db, request,
            category="settings",
            action_type="delete",
            action_title=f"حذف القسم التعليمي: {cat_name}",
            target_type="category",
            target_id=cat_uid,
            target_name=cat_name,
            always_log=True,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"فشل حذف القسم: {str(e)}")

    return {"status": "success", "message": "تم حذف القسم بنجاح!"}
