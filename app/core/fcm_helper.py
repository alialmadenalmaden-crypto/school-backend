import os
import logging
import firebase_admin
from firebase_admin import credentials, messaging

logger = logging.getLogger(__name__)

# Initialize Firebase Admin SDK
_firebase_initialized = False

try:
    cred_env = os.getenv("FIREBASE_SERVICE_ACCOUNT_KEY")
    if cred_env and cred_env.strip().startswith("{"):
        import json
        cred_dict = json.loads(cred_env)
        cred = credentials.Certificate(cred_dict)
        firebase_admin.initialize_app(cred)
        _firebase_initialized = True
        logger.info("Firebase Admin SDK initialized successfully from environment variable JSON.")
        print("Firebase Admin SDK initialized successfully from environment variable JSON.")
    else:
        cred_path = cred_env
        if not cred_path:
            cred_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "serviceAccountKey.json")
        
        if os.path.exists(cred_path):
            cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred)
            _firebase_initialized = True
            logger.info("Firebase Admin SDK initialized successfully from file certificate.")
            print("Firebase Admin SDK initialized successfully from file certificate.")
        else:
            logger.warning(f"Firebase service account key not found. Firebase functionality will be simulated.")
            print(f"WARNING: Firebase service account key not found. Push notifications will be simulated.")
except Exception as e:
    logger.error(f"Failed to initialize Firebase Admin SDK: {e}")
    print(f"ERROR: Failed to initialize Firebase Admin SDK: {e}")


def _get_android_config() -> messaging.AndroidConfig:
    return messaging.AndroidConfig(
        priority="high",
        notification=messaging.AndroidNotification(
            channel_id="khatwa_high_importance_channel",
            sound="default",
            default_sound=True,
            priority="high",
            notification_priority="PRIORITY_MAX",
            visibility="public",
            default_vibrate_timings=True,
        ),
    )


def _get_apns_config() -> messaging.APNSConfig:
    return messaging.APNSConfig(
        headers={"apns-priority": "10"},
        payload=messaging.APNSPayload(
            aps=messaging.Aps(
                sound="default",
                badge=1,
            )
        ),
    )


def send_push_notification(token: str, title: str, body: str) -> bool:
    """
    Sends a push notification to a single device token with high priority, sound and heads-up banner.
    """
    if not token:
        logger.warning("FCM token is empty. Notification skipped.")
        return False

    if not _firebase_initialized:
        print(f"[SIMULATED PUSH] Sent to token ({token}): Title: '{title}' | Body: '{body}'")
        return True

    try:
        message = messaging.Message(
            notification=messaging.Notification(
                title=title,
                body=body,
            ),
            android=_get_android_config(),
            apns=_get_apns_config(),
            data={
                "click_action": "FLUTTER_NOTIFICATION_CLICK",
                "title": str(title),
                "body": str(body),
            },
            token=token,
        )
        response = messaging.send(message)
        logger.info(f"Successfully sent single message: {response}")
        print(f"FCM PUSH SENT SUCCESS: {response}")
        return True
    except Exception as e:
        logger.error(f"Error sending Firebase notification: {e}")
        print(f"FCM PUSH SENT ERROR: {e}")
        return False


def send_broadcast_notification(tokens: list[str], title: str, body: str) -> dict:
    """
    Sends a broadcast/multicast notification to a list of device tokens with high priority, sound and heads-up banner.
    """
    valid_tokens = [t for t in tokens if t and t.strip()]
    if not valid_tokens:
        logger.warning("No valid FCM tokens provided for broadcast.")
        return {"success_count": 0, "failure_count": 0, "status": "no_tokens"}

    if not _firebase_initialized:
        print(f"[SIMULATED BROADCAST] Sent to {len(valid_tokens)} devices: Title: '{title}' | Body: '{body}'")
        return {"success_count": len(valid_tokens), "failure_count": 0, "status": "simulated"}

    try:
        message = messaging.MulticastMessage(
            notification=messaging.Notification(
                title=title,
                body=body,
            ),
            android=_get_android_config(),
            apns=_get_apns_config(),
            data={
                "click_action": "FLUTTER_NOTIFICATION_CLICK",
                "title": str(title),
                "body": str(body),
            },
            tokens=valid_tokens,
        )
        response = messaging.send_each_for_multicast(message)
        
        success_count = response.success_count
        failure_count = response.failure_count
        
        logger.info(f"Broadcast results: {success_count} success, {failure_count} failure.")
        print(f"FCM BROADCAST SENT: {success_count} succeeded, {failure_count} failed.")
        
        return {
            "success_count": success_count,
            "failure_count": failure_count,
            "status": "sent"
        }
    except Exception as e:
        logger.error(f"Error sending multicast notification: {e}")
        print(f"FCM BROADCAST ERROR: {e}")
        return {"success_count": 0, "failure_count": len(valid_tokens), "error": str(e), "status": "error"}


def send_topic_notification(topic: str, title: str, body: str) -> bool:
    """
    Sends a push notification to all devices subscribed to a topic with high priority, sound and heads-up banner.
    """
    if not _firebase_initialized:
        print(f"[SIMULATED TOPIC PUSH] Sent to topic '{topic}': Title: '{title}' | Body: '{body}'")
        return True

    try:
        message = messaging.Message(
            notification=messaging.Notification(
                title=title,
                body=body,
            ),
            android=_get_android_config(),
            apns=_get_apns_config(),
            data={
                "click_action": "FLUTTER_NOTIFICATION_CLICK",
                "title": str(title),
                "body": str(body),
            },
            topic=topic,
        )
        response = messaging.send(message)
        logger.info(f"Successfully sent topic message: {response}")
        print(f"FCM TOPIC PUSH SENT SUCCESS: {response}")
        return True
    except Exception as e:
        logger.error(f"Error sending Firebase topic notification: {e}")
        print(f"FCM TOPIC PUSH SENT ERROR: {e}")
        return False
