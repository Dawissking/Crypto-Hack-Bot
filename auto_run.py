"""
Auto-Run System - Autonomous bot launcher with auto-recovery.
Keeps the bot running 24/7, restarts on crash, manages connections.
Usage: python auto_run.py
"""
import os
import sys
import time
import signal
import subprocess
from datetime import datetime


class AutoRunner:
    """
    Autonomous launcher that keeps the trading bot running forever.
    - Starts the bot automatically
    - Restarts it if it crashes
    - Logs all activity
    - Supports pause/resume/stop commands
    """
    
    def __init__(self):
        self.bot_process = None
        self.running = True
        self.restart_count = 0
        self.max_restarts_per_hour = 5
        self.restart_times = []
        self.log_file = "auto_runner.log"
        self.bot_script = os.path.join(os.path.dirname(__file__), "main.py")
    
    def log(self, message: str):
        """Log a message with timestamp."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"[{timestamp}] {message}"
        print(log_line)
        
        with open(self.log_file, "a") as f:
            f.write(log_line + "\n")
    
    def start_bot(self):
        """Start the trading bot as a subprocess."""
        try:
            self.bot_process = subprocess.Popen(
                [sys.executable, self.bot_script],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                bufsize=1,
            )
            self.log(f"✅ Bot started (PID: {self.bot_process.pid})")
            return True
        except Exception as e:
            self.log(f"❌ Failed to start bot: {e}")
            return False
    
    def stop_bot(self):
        """Stop the trading bot gracefully."""
        if self.bot_process and self.bot_process.poll() is None:
            try:
                self.bot_process.terminate()
                self.bot_process.wait(timeout=10)
                self.log("✅ Bot stopped gracefully")
            except subprocess.TimeoutExpired:
                self.bot_process.kill()
                self.log("⚠️ Bot killed (force)")
            except:
                pass
        self.bot_process = None
    
    def restart_bot(self):
        """Restart the trading bot."""
        self.log("🔄 Restarting bot...")
        self.stop_bot()
        time.sleep(2)
        
        # Check restart rate limit
        now = time.time()
        self.restart_times = [t for t in self.restart_times if now - t < 3600]
        
        if len(self.restart_times) >= self.max_restarts_per_hour:
            self.log(f"⚠️ Too many restarts ({len(self.restart_times)}/hour). Waiting 30 minutes...")
            time.sleep(1800)  # Wait 30 minutes
            self.restart_times = []
        
        self.restart_times.append(now)
        self.restart_count += 1
        
        if self.start_bot():
            self.log(f"🔄 Restart #{self.restart_count} successful")
            return True
        return False
    
    def monitor_bot(self):
        """Monitor the bot process and restart if crashed."""
        if self.bot_process and self.bot_process.poll() is not None:
            exit_code = self.bot_process.poll()
            self.log(f"⚠️ Bot stopped (exit code: {exit_code})")
            
            # Block of code to check if bot output indicates an error
            output = ""
            try:
                output, _ = self.bot_process.communicate(timeout=5)
            except:
                pass
            
            if "KEYBOARD_INTERRUPT" in output or "Ctrl+C" in output:
                self.log("⚠️ Bot was manually stopped by user")
                self.running = False
                return
            
            self.restart_bot()
    
    def read_bot_output(self):
        """Read and display bot output."""
        if self.bot_process and self.bot_process.stdout:
            try:
                line = self.bot_process.stdout.readline()
                if line:
                    print(line.strip())
                    with open(self.log_file, "a") as f:
                        f.write(f"[BOT] {line.strip()}\n")
            except:
                pass
    
    def run(self):
        """Main auto-run loop."""
        self.log("=" * 60)
        self.log("🚀 CRYPTO HACK BOT - AUTO RUNNER v1.0")
        self.log("=" * 60)
        self.log("Starting autonomous trading system...")
        
        # Start the bot
        if not self.start_bot():
            self.log("❌ Failed to start bot. Check your setup.")
            return
        
        self.log("📡 Monitoring bot (press Ctrl+C to stop)...")
        
        # Monitor loop
        while self.running:
            try:
                self.monitor_bot()
                self.read_bot_output()
                time.sleep(1)
            except KeyboardInterrupt:
                self.log("🛑 Shutdown signal received")
                break
            except Exception as e:
                self.log(f"❌ Error in auto-runner: {e}")
                time.sleep(5)
        
        # Clean shutdown
        self.stop_bot()
        self.log("=" * 60)
        self.log(f"🏁 Auto-runner stopped. Total restarts: {self.restart_count}")
        self.log("=" * 60)
    
    def signal_handler(self, signum, frame):
        """Handle system signals."""
        self.log(f"📡 Signal received: {signum}")
        self.running = False


def main():
    """Entry point for auto-run mode."""
    runner = AutoRunner()
    
    # Handle system signals
    signal.signal(signal.SIGINT, runner.signal_handler)
    signal.signal(signal.SIGTERM, runner.signal_handler)
    
    runner.run()


if __name__ == "__main__":
    main()