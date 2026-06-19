"""
Alert system for the crypto trading bot.
Supports email and desktop notifications for important events.
"""
import os
import json
import time
import smtplib
import threading
from datetime import datetime
from typing import Dict, List, Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from config import config


class AlertManager:
    """Manages alerts and notifications for important trading events."""
    
    def __init__(self):
        self.alerts_file = "alerts_history.json"
        self.alert_history = []
        self.last_alert_time = {}
        self.cooldown_seconds = 300  # 5 minutes between same-type alerts
        self.enabled_types = {
            "trade_executed": True,
            "position_closed": True,
            "large_loss": True,
            "drawdown_warning": True,
            "daily_summary": True,
            "bot_error": True,
        }
        self._load_history()
    
    def _load_history(self):
        if os.path.exists(self.alerts_file):
            try:
                with open(self.alerts_file, 'r') as f:
                    data = json.load(f)
                    self.alert_history = data.get("history", [])[-200:]
            except Exception as e:
                print(f"[Alert] Could not load history: {e}")
    
    def _save_history(self):
        try:
            with open(self.alerts_file, 'w') as f:
                json.dump({"history": self.alert_history[-200:]}, f, indent=2, default=str)
        except Exception as e:
            print(f"[Alert] Could not save history: {e}")
    
    def _can_send(self, alert_type: str) -> bool:
        last_time = self.last_alert_time.get(alert_type)
        if not last_time:
            return True
        return (time.time() - last_time) >= self.cooldown_seconds
    
    def send_alert(self, alert_type: str, title: str, message: str, data: Dict = None):
        """
        Send an alert through configured channels.
        
        Args:
            alert_type: Type of alert (trade_executed, position_closed, large_loss, etc.)
            title: Short title for the alert
            message: Detailed message
            data: Optional data dictionary
        """
        if not self.enabled_types.get(alert_type):
            return
        
        if not self._can_send(alert_type):
            return
        
        self.last_alert_time[alert_type] = time.time()
        
        alert_record = {
            "type": alert_type,
            "title": title,
            "message": message,
            "timestamp": datetime.now().isoformat(),
            "data": data or {},
        }
        self.alert_history.append(alert_record)
        if len(self.alert_history) > 200:
            self.alert_history = self.alert_history[-200:]
        self._save_history()
        
        # Console notification
        print(f"\n{'='*60}")
        print(f"🔔 ALERT: {title}")
        print(f"{'='*60}")
        print(f"{message}")
        if data:
            print(f"Data: {json.dumps(data, indent=2, default=str)}")
        print(f"{'='*60}\n")
        
        # Desktop notification (Windows toast)
        try:
            self._send_desktop_notification(title, message)
        except Exception as e:
            print(f"[Alert] Desktop notification failed: {e}")
        
        # Email notification
        try:
            self._send_email_alert(title, message, data)
        except Exception as e:
            print(f"[Alert] Email notification failed: {e}")
    
    def _send_desktop_notification(self, title: str, message: str):
        try:
            from win10toast import ToastNotifier
            toaster = ToastNotifier()
            toaster.show_toast(title, message, duration=5, threaded=True)
        except ImportError:
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, message, title, 0x40)
            except:
                pass
    
    def _send_email_alert(self, title: str, message: str, data: Dict = None):
        email_config = config.get("alerts", "email")
        if not email_config:
            return
        
        smtp_server = email_config.get("smtp_server")
        smtp_port = email_config.get("smtp_port", 587)
        sender_email = email_config.get("sender_email")
        sender_password = email_config.get("sender_password")
        recipient_email = email_config.get("recipient_email")
        
        if not all([smtp_server, sender_email, sender_password, recipient_email]):
            return
        
        try:
            msg = MIMEMultipart()
            msg['From'] = sender_email
            msg['To'] = recipient_email
            msg['Subject'] = f"[CryptoHackBot] {title}"
            
            body = f"""
Crypto Hack Bot Alert
=====================
Title: {title}
Time: {datetime.now().isoformat()}

{message}

"""
            if data:
                body += f"\nDetails:\n{json.dumps(data, indent=2, default=str)}\n"
            
            msg.attach(MIMEText(body, 'plain'))
            
            server = smtplib.SMTP(smtp_server, smtp_port)
            server.starttls()
            server.login(sender_email, sender_password)
            server.sendmail(sender_email, recipient_email, msg.as_string())
            server.quit()
            print(f"[Alert] Email sent to {recipient_email}")
        except Exception as e:
            print(f"[Alert] Failed to send email: {e}")
    
    def get_recent_alerts(self, limit: int = 50) -> List[Dict]:
        return self.alert_history[-limit:]
    
    def configure_email(self, smtp_server: str, smtp_port: int, 
                        sender_email: str, sender_password: str, 
                        recipient_email: str):
        config.set("alerts", "email", "smtp_server", value=smtp_server)
        config.set("alerts", "email", "smtp_port", value=smtp_port)
        config.set("alerts", "email", "sender_email", value=sender_email)
        config.set("alerts", "email", "sender_password", value=sender_password)
        config.set("alerts", "email", "recipient_email", value=recipient_email)
        print(f"[Alert] Email configuration updated")
    
    def enable_alert_type(self, alert_type: str, enabled: bool = True):
        self.enabled_types[alert_type] = enabled


# Singleton
alert_manager = AlertManager()