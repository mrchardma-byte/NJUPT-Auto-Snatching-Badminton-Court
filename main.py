import requests
import time
import hashlib
from typing import Tuple, List, Dict
import json
import datetime
import urllib3

# 禁用不安全请求警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def fetch_slots(date: str, token: str) -> List[Dict]:
    """
    动态获取指定日期的所有场地 slot_id
    """
    URL = "https://wechat.njupt.edu.cn/mini_program/v4/venue/user/time/display/1"
    headers = {
        "Token": token,
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) UnifiedPCWindowsWechat(0xf254173b) XWEB/19027"
    }
    params = {"date": date}
    
    try:
        resp = requests.get(URL, params=params, headers=headers, timeout=10, verify=False)
        result = resp.json()
        if result.get("success") is True:
            # 接口返回的是嵌套列表: data -> timeFields -> stadiumInfos
            all_stadiums = []
            days_data = result.get("data", [])
            for day in days_data:
                # 只处理匹配日期的内容
                if day.get("localDate") == date:
                    for field in day.get("timeFields", []):
                        for stadium in field.get("stadiumInfos", []):
                            all_stadiums.append(stadium)
            return all_stadiums
        return []
    except Exception as e:
        print(f"获取场地失败: {e}")
        return []

def generate_fingerprint(
    slot_id: int, 
    date: str, 
    student_id: str
) -> Tuple[str, int]:
    """
    生成小程序预约所需的 fingerprint 和 timestamp
    """
    timestamp = int(time.time() * 1000)
    raw_str = f"{slot_id}|{student_id}|{date}|{timestamp}|4pGmY6s9zX"
    fingerprint = hashlib.sha256(raw_str.encode('utf-8')).hexdigest()
    return fingerprint, timestamp

def book_court(slot_id: int, date: str, student_id: str, token: str, log_queue=None, slot_name="") -> Tuple[bool, str]:
    """
    发送抢场请求并验证是否成功
    """
    def log(msg):
        full_msg = f"[{slot_name}] {msg}" if slot_name else msg
        if log_queue:
            log_queue.put(full_msg)
        print(full_msg)

    fp, ts = generate_fingerprint(slot_id=slot_id, date=date, student_id=student_id)
    URL = f"https://wechat.njupt.edu.cn/mini_program/v4/venue/user/booking/pomelo/v2/{slot_id}"
    
    headers = {
        "Token": token,
        "Referer": "https://servicewechat.com/wx3bb0b520a9e56a99/321/page-frame.html",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) UnifiedPCWindowsWechat(0xf254173b) XWEB/19027"
    }

    data = {
        "date": date,
        "fingerprint": fp,
        "timestamp": str(ts)
    }

    log(f"发送请求: URL={URL}, data={json.dumps(data)}")

    try:
        resp = requests.post(URL, headers=headers, data=data, timeout=5, verify=False)
        result = resp.json()
        
        # 验证是否成功
        if result.get("success") is True:
            detail = result.get("data", {}).get("detail", {})
            venue_name = detail.get("studentdiumName", "未知场地")
            start_time = detail.get("startTime", "")
            res_msg = f"抢场成功！场地: {venue_name}, 时间: {start_time}"
            log(res_msg)
            return True, res_msg
        else:
            err_msg = result.get("errMsg") or "请求未成功"
            res_msg = f"抢场失败: {err_msg}"
            log(res_msg)
            return False, res_msg
    except Exception as e:
        res_msg = f"请求异常: {str(e)}"
        log(res_msg)
        return False, res_msg

def start_booking_process(
    date: str,
    student_id: str,
    token: str,
    slot_a_ids: List[int],
    slot_b_ids: List[int],
    log_queue=None
):
    """
    单线程顺序抢场逻辑：先抢 A 槽，再抢 B 槽
    """
    def log(msg):
        print(msg)
        if log_queue:
            log_queue.put(msg)

    # 等待到 12:00:00
    now = datetime.datetime.now()
    target_time = now.replace(hour=12, minute=0, second=0, microsecond=0)
    
    if now < target_time:
        diff = (target_time - now).total_seconds()
        log(f"距离 12:00 还有 {int(diff)} 秒，进入倒计时...")
        
        last_logged_time = int(diff)
        while True:
            now = datetime.datetime.now()
            if now >= target_time:
                break
            
            remaining = int((target_time - now).total_seconds())
            
            # 倒计时逻辑：
            # 1. 剩余时间 > 10秒时，每5秒播报一次
            # 2. 剩余时间 <= 10秒时，每1秒播报一次
            if remaining != last_logged_time:
                if remaining > 10:
                    if remaining % 5 == 0:
                        log(f"倒计时：剩余 {remaining} 秒...")
                        last_logged_time = remaining
                else:
                    log(f"倒计时：剩余{remaining} 秒！")
                    last_logged_time = remaining
            
            # 保持高频检查，但避免空转占用过多 CPU
            time.sleep(0.01)
    
    log("=== 12:00:00 抢场开始 (顺序模式) ===")
    
    # 1. 抢 A 槽
    if slot_a_ids:
        log("开始尝试 [槽位 A]...")
        for court_id in slot_a_ids:
            success, msg = book_court(court_id, date, student_id, token, log_queue, "槽位 A")
            if success:
                log("[槽位 A] 抢场成功，停止该槽位后续尝试。")
                break
    
    # 2. 抢 B 槽 (无论 A 是否成功都会执行)
    if slot_b_ids:
        log("开始尝试 [槽位 B]...")
        for court_id in slot_b_ids:
            success, msg = book_court(court_id, date, student_id, token, log_queue, "槽位 B")
            if success:
                log("[槽位 B] 抢场成功，停止该槽位后续尝试。")
                break
            
    log("所有抢场任务已结束。")
    return True

if __name__ == "__main__":
    # 简单的本地测试
    pass
