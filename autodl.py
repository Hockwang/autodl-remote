#!/usr/bin/env python3
"""autodl — 零依赖 CLI，从 Claude Code / 终端遥控 AutoDL 实例，免去手点网页。

两套后端，认证域不同、能管的实例池也不同（见 README）：

  pro   官方「容器实例 Pro API」(https://api.autodl.com) + 开发者 Token。
        Token 长效无 exp。**只能管由 Pro API 创建的实例**——网页控制台手动
        租的机器不在此池（pro list 看不到、pro status 返回 RecordNotFound）。
        → 今后要全自动开关的机器，用 `autodl pro create` 起，才归它管。

  web   网页控制台内部 API (https://www.autodl.com) + 登录 JWT。
        能管**控制台手动创建的实例**（多数人是这种）。JWT 有 exp（约 60 天），
        且不由本 CLI 自动获取——需人工从已登录页面取一次填进 env（见 `autodl web help`）。

凭证读取顺序：环境变量 > ~/key/autodl.env。绝不把凭证写进本仓工作树。
  AUTODL_TOKEN     开发者 Token（pro 后端）
  AUTODL_WEB_JWT   控制台登录 JWT（web 后端，可选）

用法举例：
  autodl pro list                    # Pro API 池里的实例
  autodl stock                       # 西北B区 GPU 现货（默认区）
  autodl pro power-on  <uuid>
  autodl pro power-off <uuid>
  autodl web list                    # 控制台池（网页手动租的机器在这）
  autodl web power-off <uuid>
  autodl web power-on  <uuid> [--no-gpu]   # --no-gpu = 无卡模式(0.1 元档,只取数据)
"""
import argparse
import json
import os
import sys
import urllib.request
import urllib.error

ENV_FILE = os.path.expanduser("~/key/autodl.env")
PRO_BASE = "https://api.autodl.com"
WEB_BASE = "https://www.autodl.com"


def _load_env():
    """只吃 NAME=VALUE 行，忽略注释/裸值行（env 文件里可能混有裸值行，直接 source 会把密钥当命令执行）。"""
    vals = {}
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                if k.isidentifier():
                    vals[k] = v.strip()
    # 环境变量覆盖文件
    for k in ("AUTODL_TOKEN", "AUTODL_WEB_JWT"):
        if os.environ.get(k):
            vals[k] = os.environ[k]
    return vals


def _req(url, token, body=None, method="POST", timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", token)
    req.add_header("Content-Type", "application/json;charset=UTF-8")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode()
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
    except urllib.error.URLError as e:
        return {"code": "NetworkError", "msg": str(e.reason)}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"code": "BadResponse", "msg": raw[:300]}


def _die(msg, rc=1):
    print(msg, file=sys.stderr)
    sys.exit(rc)


def _need(env, key, backend):
    tok = env.get(key)
    if not tok:
        _die(f"[{backend}] 缺凭证 {key}（填到 {ENV_FILE} 或设为环境变量）。"
             + ("\n  取法：在已登录的 AutoDL 页面控制台运行 copy('AUTODL_WEB_JWT='+localStorage.token)，"
                "粘进 ~/key/autodl.env" if key == "AUTODL_WEB_JWT" else ""))
    return tok


# ---------------- pro 后端（官方 API） ----------------

def pro_list(env, args):
    tok = _need(env, "AUTODL_TOKEN", "pro")
    r = _req(f"{PRO_BASE}/api/v1/dev/instance/pro/list", tok,
             {"page_index": 1, "page_size": 50})
    if r.get("code") != "Success":
        _die(f"[pro list] {r.get('code')}: {r.get('msg')}")
    lst = (r.get("data") or {}).get("list") or []
    if not lst:
        print("(Pro API 池内无实例。网页控制台手动租的机器不在此池——用 `autodl web list` 看那些。)")
        return
    for it in lst:
        print(f"{it.get('uuid'):24}  {it.get('status',''):10}  {it.get('machine_alias','') or it.get('instance_name','')}")


def pro_status(env, args):
    tok = _need(env, "AUTODL_TOKEN", "pro")
    r = _req(f"{PRO_BASE}/api/v1/dev/instance/pro/status?instance_uuid={args.uuid}",
             tok, None, method="GET")
    print(json.dumps(r, ensure_ascii=False, indent=2))


def pro_power_on(env, args):
    tok = _need(env, "AUTODL_TOKEN", "pro")
    r = _req(f"{PRO_BASE}/api/v1/dev/instance/pro/power_on", tok,
             {"instance_uuid": args.uuid, "payload": "gpu"})
    print(json.dumps(r, ensure_ascii=False))


def pro_power_off(env, args):
    tok = _need(env, "AUTODL_TOKEN", "pro")
    r = _req(f"{PRO_BASE}/api/v1/dev/instance/pro/power_off", tok,
             {"instance_uuid": args.uuid})
    print(json.dumps(r, ensure_ascii=False))


def pro_release(env, args):
    if not args.yes:
        _die("release 会永久销毁实例+数据盘，不可恢复。确认请加 --yes。")
    tok = _need(env, "AUTODL_TOKEN", "pro")
    r = _req(f"{PRO_BASE}/api/v1/dev/instance/pro/release", tok,
             {"instance_uuid": args.uuid})
    print(json.dumps(r, ensure_ascii=False))


# ---------------- web 后端（控制台内部 API） ----------------

def web_list(env, args):
    tok = _need(env, "AUTODL_WEB_JWT", "web")
    r = _req(f"{WEB_BASE}/api/v1/instance", tok,
             {"date_from": "", "date_to": "", "page_index": 1, "page_size": 50,
              "status": [], "charge_type": []})
    if r.get("code") != "Success":
        _die(f"[web list] {r.get('code')}: {r.get('msg')}（JWT 可能过期，重取）")
    lst = (r.get("data") or {}).get("list") or []
    for it in lst:
        region = it.get("region_name", "") or it.get("region_sign", "")
        print(f"{it.get('uuid'):24}  {it.get('status',''):10}  "
              f"{it.get('machine_alias','') or it.get('instance_name',''):12}  {region}")


# 实例记录里会带 SSH root 明文密码等敏感字段。默认打码——这类输出很容易被
# 重定向进日志、贴进 issue、或落进 AI agent 的会话记录，一旦外泄别人就能登进机器。
# 真要看用 --show-secrets（自己确认终端不被记录）。
SECRET_FIELDS = ("root_password", "password", "proxy_password", "jupyter_token", "token")


def _mask(rec, show):
    if show:
        return rec
    out = dict(rec)
    for k in out:
        if k in SECRET_FIELDS and out[k]:
            out[k] = "***已打码（--show-secrets 查看）***"
    return out


def web_status(env, args):
    tok = _need(env, "AUTODL_WEB_JWT", "web")
    r = _req(f"{WEB_BASE}/api/v1/instance", tok,
             {"date_from": "", "date_to": "", "page_index": 1, "page_size": 50,
              "status": [], "charge_type": []})
    lst = (r.get("data") or {}).get("list") or []
    for it in lst:
        if it.get("uuid") == args.uuid:
            print(json.dumps(_mask(it, args.show_secrets), ensure_ascii=False, indent=2))
            return
    _die(f"未找到实例 {args.uuid}")


def web_power_on(env, args):
    tok = _need(env, "AUTODL_WEB_JWT", "web")
    payload = "non_gpu" if args.no_gpu else "gpu"
    r = _req(f"{WEB_BASE}/api/v1/instance/power_on", tok,
             {"instance_uuid": args.uuid, "payload": payload})
    print(json.dumps(r, ensure_ascii=False))


def web_power_off(env, args):
    tok = _need(env, "AUTODL_WEB_JWT", "web")
    r = _req(f"{WEB_BASE}/api/v1/instance/power_off", tok,
             {"instance_uuid": args.uuid})
    print(json.dumps(r, ensure_ascii=False))


def _web_instance(env, uuid):
    """按 uuid 取控制台实例完整记录。"""
    tok = _need(env, "AUTODL_WEB_JWT", "web")
    r = _req(f"{WEB_BASE}/api/v1/instance", tok,
             {"date_from": "", "date_to": "", "page_index": 1, "page_size": 50,
              "status": [], "charge_type": []})
    for it in (r.get("data") or {}).get("list") or []:
        if it.get("uuid") == uuid:
            return it
    _die(f"未找到实例 {uuid}")


def web_machines(env, args):
    """搜索可租主机（克隆目标选机用）。端点/参数逆向自控制台克隆页。"""
    tok = _need(env, "AUTODL_WEB_JWT", "web")
    r = _req(f"{WEB_BASE}/api/v1/machine/search", tok,
             {"charge_type": "payg", "region_sign_list": [args.region] if args.region else [],
              "gpu_type_name": [args.gpu] if args.gpu else [], "machine_tag_name": [],
              "gpu_idle_num": 1, "mount_net_disk": False, "cpu_arch": [], "chip_corp": [],
              "page_index": 1, "page_size": args.limit})
    if r.get("code") != "Success":
        _die(f"[web machines] {r.get('code')}: {r.get('msg')}")
    for it in (r.get("data") or {}).get("list") or []:
        print(f"{it.get('machine_id'):14} {it.get('machine_alias','') or '':8} "
              f"{it.get('region_name','') or it.get('region_sign',''):8} "
              f"{it.get('gpu_order_num') or it.get('snapshot_gpu_alias_name',''):16} "
              f"空闲 {it.get('gpu_idle_num','?')}/{it.get('gpu_all_num','?')}  "
              f"¥{(it.get('payg_price') or 0)/1000:.2f}/h")


def web_clone(env, args):
    """克隆控制台实例（按量计费）。payload 逆向自克隆页 index.e430a331.js 的 S()。
    默认：目标=源同宿主机（拷贝最快）、复制数据盘、扩容跟源一致。"""
    tok = _need(env, "AUTODL_WEB_JWT", "web")
    src = _web_instance(env, args.uuid)
    machine_id = args.machine_id or src["machine_id"]
    expand = (args.expand_gb * 1024 ** 3) if args.expand_gb is not None \
        else src.get("expand_data_disk_size", 0)
    body = {
        "instance_uuid": args.uuid,
        "instance_info": {
            "machine_id": machine_id,
            "charge_type": "payg",
            "req_gpu_amount": args.gpu_num,
            "image": src.get("image", ""),
            "instance_name": args.name or "",
            "private_image_uuid": src.get("private_image_uuid", "") or "",
            "reproduction_uuid": src.get("reproduction_uuid", "") or "",
            "cg_application_uuid": "",
            "cg_application_info": {},
            "expand_data_disk": expand,
            "copy_data_disk_after_clone": not args.no_copy_data,
            "keep_src_user_service_address_after_clone": False,
            "reproduction_id": 0,
            "ft_sparse": False,
        },
        "price_info": {
            "coupon_id_list": [],
            "machine_id": machine_id,
            "charge_type": "payg",
            "duration": 1,
            "num": args.gpu_num,
            "expand_data_disk": expand,
        },
    }
    print(f"克隆 {args.uuid} → 机器 {machine_id}  复制数据盘={not args.no_copy_data}  "
          f"扩容={expand // 1024**3}G", file=sys.stderr)
    r = _req(f"{WEB_BASE}/api/v1/order/instance/clone/payg", tok, body)
    print(json.dumps(r, ensure_ascii=False))


def web_help(env, args):
    print(__doc__)
    print("web 后端需要登录 JWT。取法（一次性，约 60 天有效）：")
    print("  1. 浏览器登录 https://www.autodl.com/console/instance/list")
    print("  2. F12 控制台运行： copy('AUTODL_WEB_JWT=' + localStorage.token)")
    print("  3. 粘贴进 ~/key/autodl.env（新起一行）")


# ---------------- 通用 ----------------

def stock(env, args):
    tok = _need(env, "AUTODL_TOKEN", "pro")
    r = _req(f"{PRO_BASE}/api/v1/dev/machine/region/gpu_stock", tok,
             {"region_sign": args.region, "cuda_v_from": args.cuda_from,
              "cuda_v_to": args.cuda_to})
    if r.get("code") != "Success":
        _die(f"[stock] {r.get('code')}: {r.get('msg')}")
    for row in (r.get("data") or []):
        for gpu, info in row.items():
            print(f"{gpu:16}  空闲 {info.get('idle_gpu_num'):>4} / {info.get('total_gpu_num')}")


def build_parser():
    p = argparse.ArgumentParser(prog="autodl", description="AutoDL 实例遥控 CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    # stock（顶层快捷）
    s = sub.add_parser("stock", help="GPU 现货库存")
    s.add_argument("region", nargs="?", default="westDC2", help="区域 sign，默认 westDC2(西北B区)")
    s.add_argument("--cuda-from", type=int, default=113)
    s.add_argument("--cuda-to", type=int, default=128)
    s.set_defaults(func=stock)

    # pro 组
    pro = sub.add_parser("pro", help="官方 Pro API 后端").add_subparsers(dest="sub", required=True)
    pro.add_parser("list", help="列出 Pro 池实例").set_defaults(func=pro_list)
    x = pro.add_parser("status", help="实例状态"); x.add_argument("uuid"); x.set_defaults(func=pro_status)
    x = pro.add_parser("power-on", help="开机(有卡)"); x.add_argument("uuid"); x.set_defaults(func=pro_power_on)
    x = pro.add_parser("power-off", help="关机"); x.add_argument("uuid"); x.set_defaults(func=pro_power_off)
    x = pro.add_parser("release", help="销毁(不可逆)"); x.add_argument("uuid"); x.add_argument("--yes", action="store_true"); x.set_defaults(func=pro_release)

    # web 组
    web = sub.add_parser("web", help="控制台后端(网页手动租的实例)").add_subparsers(dest="sub", required=True)
    web.add_parser("list", help="列出控制台实例").set_defaults(func=web_list)
    x = web.add_parser("status", help="实例详情(敏感字段默认打码)")
    x.add_argument("uuid")
    x.add_argument("--show-secrets", action="store_true",
                   help="显示 root 密码等敏感字段(注意别让输出进日志/会话记录)")
    x.set_defaults(func=web_status)
    x = web.add_parser("power-on", help="开机"); x.add_argument("uuid"); x.add_argument("--no-gpu", action="store_true", help="无卡模式(只取数据)"); x.set_defaults(func=web_power_on)
    x = web.add_parser("power-off", help="关机"); x.add_argument("uuid"); x.set_defaults(func=web_power_off)
    x = web.add_parser("machines", help="搜索可租主机(克隆选机)")
    x.add_argument("--gpu", default=None, help='GPU 名过滤，如 "RTX PRO 6000"')
    x.add_argument("--region", default=None, help="区域 sign，如 west-B")
    x.add_argument("--limit", type=int, default=10)
    x.set_defaults(func=web_machines)
    x = web.add_parser("clone", help="克隆实例(按量计费；默认同宿主机+复制数据盘)")
    x.add_argument("uuid", help="源实例 uuid")
    x.add_argument("--machine-id", default=None, help="目标机器 id（默认=源同宿主机）")
    x.add_argument("--gpu-num", type=int, default=1)
    x.add_argument("--expand-gb", type=int, default=None, help="数据盘扩容 GB（默认跟源一致）")
    x.add_argument("--name", default=None, help="新实例名")
    x.add_argument("--no-copy-data", action="store_true", help="不复制数据盘")
    x.set_defaults(func=web_clone)
    web.add_parser("help", help="登录 JWT 取法").set_defaults(func=web_help)

    return p


def main():
    args = build_parser().parse_args()
    env = _load_env()
    args.func(env, args)


if __name__ == "__main__":
    main()
