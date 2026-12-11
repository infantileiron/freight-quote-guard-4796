PROFILE = {"title": "渚线零担·报价费用披露护栏", "summary": "渚线零担的 6 人报价组试运行单列费用明细，对小件非危险货展示发货与送达两种报价摘要。财务关心客户确认是否沿用了报价原样。不同报价入口共享账户，旧版回执可能错误地计入新轮试验。",
           "direction": "费用披露互斥实验与报价一致性护栏", "object": "非危险零担结算报价、费用披露展现和实际确认金额",
           "outcome": "按账户入口返回核销安全的报价披露样式及金额一致性回落原因",
           "workflow": ["08:15 装入南湾零担两条人工报价。", "08:30 为约定账户生成披露摘要和报价凭证。",
                        "09:00 采集未包含临时上楼费的确认回执。", "09:05 核对独立入口与账户范围不会串组。",
                        "09:20 差异回执超过财务阈值时停止新样式。", "09:25 继续走该票总价兜底并保留差额。"]}
EXPERIMENT = {"id": "EXP-55", "kind": "experiment", "revision": 1, "rollout": 10000, "state": "open",
              "channel": "account-web", "cohort": "monthly", "from": 20, "until": 80}
QUOTE = {"id": "FQ-620", "kind": "quote", "title": "South quay pallet", "revision": 1, "state": "available",
         "channel": "account-web", "base": 4100, "service": 700, "insurance": 200, "expires": 70}
MAIN = {"text": "south quay", "account": "west-mill", "cohort": "monthly", "channel": "account-web", "minute": 40}
SEED = {"id": "FD-630", "kind": "exposure", "quote_id": "FQ-620", "quote_revision": 1, "experiment_revision": 1,
        "experiment": "EXP-55", "account": "west-mill", "channel": "account-web", "actor": "demo-viewer",
        "band": "itemized", "amount": 5000, "minute": 30, "state": "seen"}
RECORDS = [QUOTE, EXPERIMENT, SEED, {**SEED, "id": "FD-629", "account": "west-tint", "state": "confirmed",
           "amount_seen": 5100, "confirmed_minute": 36, "mismatch": True}]
POLICY = {"minute": 40, "channels": ["account-web", "desk"], "cohorts": ["monthly", "one-off"], "confirm_age": 9,
          "failure_limit_bp": 4000, "min_confirmations": 2, "currency": "CNY", "tolerance": 0}
OTHER_POLICY = {**POLICY, "min_confirmations": 3}
DEMOS = [(MAIN, "FQ-620"), ({**MAIN, "cohort": "one-off"}, "FQ-620"), ({**MAIN, "channel": "desk"}, None),
         ({**MAIN, "minute": 70}, None), ({**MAIN, "text": "east quay"}, None)]
COMMANDS = {"register_disclosure": "将本轮披露与账户、渠道、报价修订绑定以记录曝光。",
            "confirm_charged_total": "按曝光注册确认金额，并在当前轮实验超阈值时停止分流。"}
VIEWER_COMMANDS = {"register_disclosure"}
PUBLISHER_COMMANDS = {"confirm_charged_total"}
