import os
import json
import random
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import Header

CODES_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "verification_codes.json")

def generate_and_save_otp(email: str) -> str:
    """Generates a 6-digit OTP and saves it to a local JSON file."""
    code = f"{random.randint(100000, 999999)}"
    
    # Load existing codes
    codes = {}
    if os.path.exists(CODES_FILE):
        try:
            with open(CODES_FILE, 'r', encoding='utf-8') as f:
                codes = json.load(f)
        except Exception:
            pass
            
    # Save the new code with a timestamp (expires in 15 minutes)
    codes[email] = {
        "code": code,
        "expires_at": (datetime.utcnow() + timedelta(minutes=15)).isoformat()
    }
    
    try:
        with open(CODES_FILE, 'w', encoding='utf-8') as f:
            json.dump(codes, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving OTP code to local JSON: {e}")
        
    return code

def verify_saved_otp(email: str, input_code: str) -> bool:
    """Verifies if the OTP code is correct and not expired."""

    if not os.path.exists(CODES_FILE):
        return False
        
    try:
        with open(CODES_FILE, 'r', encoding='utf-8') as f:
            codes = json.load(f)
    except Exception:
        return False
        
    if email not in codes:
        return False
        
    data = codes[email]
    saved_code = data.get("code")
    expires_at_str = data.get("expires_at")
    
    try:
        expires_at = datetime.fromisoformat(expires_at_str)
        if datetime.utcnow() > expires_at:
            # Expired
            return False
    except Exception:
        return False
        
    if saved_code == input_code:
        # Code matches, remove it
        try:
            del codes[email]
            with open(CODES_FILE, 'w', encoding='utf-8') as f:
                json.dump(codes, f, indent=4, ensure_ascii=False)
        except Exception:
            pass
        return True
        
    return False

CONFIG_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "email_config.json")

def send_otp_email(to_email: str, code: str) -> bool:
    """Sends a beautifully formatted HTML email with the verification OTP code for Khatwa Platform."""
    
    html_body = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>رمز التحقق — منصة خُطوة</title>
</head>
<body style="margin: 0; padding: 30px 15px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; direction: rtl; text-align: right; color: #1e293b;">
    <div style="max-width: 520px; margin: 0 auto; background-color: #ffffff; border-radius: 20px; overflow: hidden; box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.08), 0 8px 10px -6px rgba(0, 0, 0, 0.04); border: 1px solid #e2e8f0;">
        
        <!-- Header Banner -->
        <div style="background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%); padding: 36px 24px; text-align: center; color: #ffffff;">
            <div style="display: inline-block; background: rgba(255, 255, 255, 0.15); padding: 8px 20px; border-radius: 50px; font-size: 13px; font-weight: 600; letter-spacing: 0.5px; margin-bottom: 12px; backdrop-filter: blur(10px);">
                🎓 منظومة خُطوة التعليمية الذكية
            </div>
            <h1 style="margin: 0; font-size: 26px; font-weight: 800; letter-spacing: -0.5px;">رمز تأكيد الحساب</h1>
            <p style="margin: 8px 0 0 0; font-size: 14px; opacity: 0.9;">بوابتك الذكية للتدريب والتعليم الأكاديمي والمهني</p>
        </div>

        <!-- Body Content -->
        <div style="padding: 32px 28px;">
            <p style="margin: 0 0 12px 0; font-size: 16px; font-weight: 700; color: #0f172a;">مرحباً بك،</p>
            <p style="margin: 0 0 24px 0; font-size: 14px; line-height: 1.7; color: #475569;">
                شكراً لانضمامك إلى <strong>منصة خُطوة</strong>. يرجى استخدام رمز التحقق التالي لإتمام تسجيل حسابك وتفعيله بأمان:
            </p>

            <!-- OTP Box -->
            <div style="background: linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%); border: 2px dashed #93c5fd; border-radius: 16px; padding: 24px 16px; text-align: center; margin: 24px 0;">
                <div style="font-size: 12px; font-weight: 600; color: #64748b; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 8px;">
                    رمز التحقق الخاص بك (OTP)
                </div>
                <div style="font-size: 38px; font-weight: 900; color: #1d4ed8; letter-spacing: 10px; font-family: 'Courier New', Courier, monospace; text-shadow: 0 1px 2px rgba(0,0,0,0.05); user-select: all;">
                    {code}
                </div>
                <div style="font-size: 12px; color: #64748b; margin-top: 10px;">
                    ⏳ هذا الرمز صالح للاستخدام لمدة <strong>15 دقيقة</strong> فقط
                </div>
            </div>

            <!-- Security Notice -->
            <div style="background-color: #fef2f2; border-right: 4px solid #ef4444; border-radius: 8px; padding: 12px 16px; margin: 24px 0;">
                <p style="margin: 0; font-size: 12px; line-height: 1.6; color: #991b1b;">
                    <strong>تنبيه أمني هام:</strong> فريق عمل «خُطوة» لن يطلب منك هذا الرمز أبداً عبر الهاتف أو وسائل التواصل. يرجى عدم مشاركته مع أي شخص لحماية حسابك وبياناتك.
                </p>
            </div>

            <p style="margin: 24px 0 0 0; font-size: 13px; line-height: 1.6; color: #64748b;">
                إذا لم تقم بطلب هذا الرمز أو لم تحاول إنشاء حساب في منصة خُطوة، يمكنك تجاهل هذه الرسالة بأمان وسلام.
            </p>
        </div>

        <!-- Footer -->
        <div style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 20px 24px; text-align: center;">
            <p style="margin: 0; font-size: 12px; color: #94a3b8; line-height: 1.6;">
                © 2026 منظومة خُطوة الذكية — لكافة المعاهد والجامعات والمراكز التدريبية.<br>
                صنعاء — الجمهورية اليمنية
            </p>
        </div>
    </div>
</body>
</html>
    """

    # 1. Primary method: Brevo Transactional Email API (Direct Inbox delivery over HTTPS Port 443)
    brevo_api_key = os.getenv("BREVO_API_KEY", "")
    if not brevo_api_key and os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
                brevo_api_key = cfg.get("brevo_api_key", "")
        except Exception:
            pass

    if brevo_api_key:
        import urllib.request
        try:
            url = "https://api.brevo.com/v3/smtp/email"
            headers = {
                "accept": "application/json",
                "api-key": brevo_api_key,
                "content-type": "application/json"
            }
            payload = {
                "sender": {
                    "name": "منظومة خُطوة التعليمية",
                    "email": "khatwa.platform.ye@gmail.com"
                },
                "to": [
                    {
                        "email": to_email
                    }
                ],
                "subject": f"{code} هو رمز التحقق الخاص بك — منصة خُطوة",
                "htmlContent": html_body
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=12) as response:
                resp_text = response.read().decode("utf-8")
                print(f"BREVO EMAIL SUCCESS to {to_email}: {resp_text}")
                return True
        except Exception as brevo_err:
            print(f"BREVO EMAIL ERROR to {to_email}: {brevo_err}, falling back to Webhook...")

    # 2. Secondary fallback: Google Apps Script Webhook (Works over HTTPS Port 443)
    default_webhook = "https://script.google.com/macros/s/AKfycbwwIndNZISZY_NlpFLL1o1_dVkNHdvWHTR0jvaehXMOD7J9W3OkF5LSLhg8iJFhjP2o/exec"
    webhook_url = os.getenv("GOOGLE_SCRIPT_WEBHOOK_URL", default_webhook)
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
                webhook_url = cfg.get("google_script_webhook_url", webhook_url)
        except Exception:
            pass

    if webhook_url:
        import urllib.request
        try:
            payload = {
                "to": to_email,
                "subject": f"{code} هو رمز التحقق الخاص بك — منصة خُطوة",
                "html": html_body
            }
            req = urllib.request.Request(
                webhook_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as response:
                resp_text = response.read().decode("utf-8")
                print(f"GOOGLE APPS SCRIPT EMAIL SUCCESS to {to_email}: {resp_text}")
                return True
        except Exception as webhook_err:
            print(f"GOOGLE APPS SCRIPT EMAIL ERROR to {to_email}: {webhook_err}, falling back...")

    # 3. Third fallback: Try sending via Resend API Key if configured
    resend_api_key = os.getenv("RESEND_API_KEY", "")
    if resend_api_key:
        import urllib.request
        try:
            url = "https://api.resend.com/emails"
            headers = {
                "Authorization": f"Bearer {resend_api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "from": "Khatwa Platform <onboarding@resend.dev>",
                "to": to_email,
                "subject": f"{code} هو رمز التحقق الخاص بك — منصة خُطوة",
                "html": html_body
            }
            data_encoded = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data_encoded, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as response:
                print(f"RESEND EMAIL SUCCESS to {to_email}: {response.read().decode('utf-8')}")
                return True
        except Exception as e:
            print(f"RESEND EMAIL ERROR, falling back to SMTP: {e}")

    # 3. SMTP Config using official Khatwa credentials
    smtp_server = "smtp.gmail.com"
    smtp_port = 587
    smtp_username = "khatwa.platform.ye@gmail.com"
    smtp_password = os.getenv("SMTP_PASSWORD", "")

    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                smtp_server = config.get("smtp_server", smtp_server)
                smtp_port = config.get("smtp_port", smtp_port)
                smtp_username = config.get("smtp_username", smtp_username)
                smtp_password = config.get("smtp_password", smtp_password)
        except Exception:
            pass

    smtp_server = os.getenv("SMTP_SERVER", smtp_server)
    smtp_port = int(os.getenv("SMTP_PORT", str(smtp_port)))
    smtp_username = os.getenv("SMTP_USERNAME", smtp_username)
    smtp_password = os.getenv("SMTP_PASSWORD", smtp_password)

    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = str(Header('منظومة خُطوة التعليمية', 'utf-8')) + f" <{smtp_username}>"
        msg['To'] = to_email
        msg['Subject'] = str(Header(f"{code} هو رمز التحقق الخاص بك — منصة خُطوة", 'utf-8'))
        msg.attach(MIMEText(html_body, 'html', 'utf-8'))
        
        server = smtplib.SMTP(smtp_server, smtp_port, timeout=15)
        server.starttls()
        server.login(smtp_username, smtp_password)
        server.sendmail(smtp_username, to_email, msg.as_string())
        server.quit()
        print(f"SMTP EMAIL SENT SUCCESS to {to_email}")
        return True
    except Exception as smtp_err:
        print(f"SMTP EMAIL SENT ERROR to {to_email}: {smtp_err}")
        return False
