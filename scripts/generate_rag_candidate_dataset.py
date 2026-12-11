from __future__ import annotations

# ruff: noqa: E501
import argparse
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from evalhub.demos.advanced_rag import DEMO_CORPUS
from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    EvidenceLocator,
    RagExpected,
    RelevantEvidence,
    TargetInput,
    TestCase,
)

CASES = [
    ("refund-window-30d", "退款期限是多少天？", "签收后 30 天内提交退款申请。", ["退款期限为签收后 30 天"], ["refund#1"], "single-document", "easy"),
    ("refund-over-30d", "超过 30 天还能退款吗？", "可以申请人工审核，是否退款以审核结果为准。", ["超过 30 天可申请人工审核", "退款结果以审核为准"], ["refund#2"], "multi-condition", "medium"),
    ("refund-fresh-food", "生鲜质量问题需要退回商品吗？", "生鲜商品因质量问题可优先退款，无需退回商品。", ["生鲜质量问题可优先退款", "无需退回商品"], ["refund#3"], "business-rule", "medium"),
    ("refund-international", "海外订单退款需要多少天？", "现有资料不足，无法确认海外订单退款时限。", [], [], "unanswerable", "medium"),
    ("return-seven-days", "拆封商品还能无理由退货吗？", "不影响二次销售时可在 7 天内申请无理由退货。", ["拆封不影响二次销售可退货", "期限为 7 天"], ["returns#1"], "single-document", "easy"),
    ("return-exclusions", "已激活软件可以无理由退货吗？", "已激活软件不支持无理由退货。", ["已激活软件不支持无理由退货"], ["returns#2"], "business-rule", "easy"),
    ("return-custom-item", "定制商品可以无理由退货吗？", "定制商品不支持无理由退货。", ["定制商品不支持无理由退货"], ["returns#2"], "similar-distractor", "easy"),
    ("return-refund-multi-doc", "拆封但完好的商品退款期限如何判断？", "无理由退货期限为 7 天；退款申请通常需要在签收后 30 天内提交。", ["无理由退货期限为 7 天", "退款申请期限为签收后 30 天"], ["returns#1", "refund#1"], "multi-document", "hard"),
    ("shipping-standard", "普通快递多久送达？", "普通快递预计 3-5 个工作日送达。", ["普通快递需要 3-5 个工作日"], ["shipping#1"], "single-document", "easy"),
    ("shipping-remote", "偏远地区配送要多久？", "偏远地区可能需要 7 个工作日。", ["偏远地区可能需要 7 个工作日"], ["shipping#1"], "single-document", "easy"),
    ("shipping-tracking", "在哪里查看物流单号？", "订单发货后可在订单详情查看物流单号和最新节点。", ["物流单号在订单详情查看", "订单详情包含最新物流节点"], ["shipping#2"], "single-document", "easy"),
    ("shipping-same-day", "支持同城当日达吗？", "现有资料不足，无法确认是否支持同城当日达。", [], [], "unanswerable", "easy"),
    ("warranty-quality", "保修期内质量问题如何维修？", "非人为质量问题可免费维修或更换。", ["非人为质量问题可免费维修", "非人为质量问题可更换"], ["warranty#1"], "single-document", "easy"),
    ("warranty-human-damage", "人为损坏可以免费保修吗？", "不可以，人为损坏可选择付费维修。", ["人为损坏不属于免费保修", "人为损坏可选择付费维修"], ["warranty#2"], "business-rule", "medium"),
    ("warranty-invoice-multi-hop", "保修维修后还能补开发票吗？", "订单完成后 90 天内可申请电子发票。", ["订单完成后 90 天内可申请电子发票"], ["invoice#1"], "multi-hop", "medium"),
    ("warranty-duration", "手机保修期是几年？", "现有资料不足，无法确认具体保修年限。", [], [], "unanswerable", "easy"),
    ("payment-methods", "支持哪些支付方式？", "支持微信、支付宝和主流银行卡支付。", ["支持微信支付", "支持支付宝", "支持主流银行卡"], ["payment#1"], "single-document", "easy"),
    ("payment-corporate", "企业采购可以怎么付款？", "可申请对公转账，审核通过后生成付款账户。", ["企业采购可申请对公转账", "审核后生成付款账户"], ["payment#2"], "business-rule", "medium"),
    ("payment-installment", "支持 24 期免息分期吗？", "现有资料不足，无法确认分期政策。", [], [], "unanswerable", "medium"),
    ("invoice-window", "订单完成后多久可以开票？", "订单完成后可在 90 天内申请电子发票。", ["90 天内可申请电子发票"], ["invoice#1"], "single-document", "easy"),
    ("invoice-red-flush", "电子发票抬头填错怎么办？", "需要先申请红冲。", ["发票抬头和税号不能直接修改", "修改前需要申请红冲"], ["invoice#2"], "business-rule", "medium"),
    ("invoice-after-payment", "对公转账订单怎么开发票？", "订单完成后 90 天内可申请电子发票。", ["订单完成后可申请电子发票"], ["payment#2", "invoice#1"], "multi-document", "hard"),
    ("invoice-paper", "支持纸质专用发票吗？", "现有资料不足，无法确认是否支持纸质专用发票。", [], [], "unanswerable", "medium"),
    ("privacy-account-deletion", "注销账号后多久删除个人资料？", "个人资料将在 15 个工作日内删除或匿名化。", ["注销后 15 个工作日内处理个人资料", "处理方式包括删除或匿名化"], ["privacy#1"], "single-document", "medium"),
    ("privacy-legal-retention", "注销后交易记录会立即删除吗？", "依法需要保留的交易记录不随账号注销立即删除。", ["依法需要保留的交易记录不会立即删除"], ["privacy#2"], "business-rule", "medium"),
    ("privacy-one-day", "个人资料能在注销后一天内删除吗？", "现有资料只承诺 15 个工作日内处理，无法确认一天内完成。", [], [], "unanswerable", "hard"),
    ("account-lock-rule", "密码输错几次会锁账号？", "连续输错 5 次后账号会锁定 30 分钟。", ["连续输错 5 次会锁定账号", "锁定时长为 30 分钟"], ["account#1"], "single-document", "easy"),
    ("account-otp", "收不到验证码怎么办？", "可通过人工客服完成身份核验。", ["无法接收验证码可联系人工客服", "人工客服会完成身份核验"], ["account#2"], "business-rule", "medium"),
    ("account-unlock-instant", "账号锁定后可以立即人工解锁吗？", "现有资料不足，无法确认是否支持立即人工解锁。", [], [], "unanswerable", "medium"),
    ("promotion-expired", "过期优惠券会补发吗？", "过期后不补发。", ["优惠券过期后不补发"], ["promotion#1"], "single-document", "easy"),
    ("promotion-stack-current", "满减券可以和积分抵扣一起用吗？", "可以，同一订单默认只能使用一张满减券，可与积分抵扣同时使用。", ["默认只能使用一张满减券", "满减券可与积分抵扣同时使用"], ["promotion#2"], "multi-condition", "medium"),
    ("promotion-version-conflict", "积分和满减券能否无条件叠加？", "现行规则只是满减券可与积分抵扣同时使用，旧版无条件叠加规则已过时。", ["现行规则允许满减券与积分抵扣同时使用", "旧版无条件叠加规则是历史版本"], ["promotion#2", "promotion_legacy#1"], "conflicting-information", "hard"),
    ("promotion-two-coupons", "同一订单可以用两张满减券吗？", "默认只能使用一张满减券。", ["同一订单默认只能使用一张满减券"], ["promotion#2"], "similar-distractor", "easy"),
    ("service-hours", "人工客服服务时间是什么？", "每天 09:00-22:00。", ["人工客服每天 09:00 到 22:00 在线"], ["service#1"], "single-document", "easy"),
    ("service-ticket", "非服务时间可以提交问题吗？", "可以提交工单，客服会在下一个工作时段处理。", ["非服务时间可提交工单", "下一个工作时段处理"], ["service#2"], "business-rule", "easy"),
    ("service-phone", "人工客服电话是多少？", "现有资料不足，无法提供客服电话。", [], [], "unanswerable", "easy"),
    ("delivery-price-table", "次日达配送费是多少？", "次日达 12 元。", ["次日达配送费为 12 元"], ["delivery_price#1"], "table", "medium"),
    ("delivery-free-threshold", "订单满多少可以免次日达费用？", "订单满 99 元可免次日达费用，偏远地区附加费不参与减免。", ["满 99 元免次日达费用", "偏远地区附加费不参与减免"], ["delivery_price#2"], "table", "medium"),
    ("delivery-remote-fee", "偏远地区次日达还要加钱吗？", "偏远地区加收 8 元，且附加费不参与满额减免。", ["偏远地区加收 8 元", "附加费不参与减免"], ["delivery_price#1", "delivery_price#2"], "table", "hard"),
    ("delivery-remote-multi-hop", "偏远地区普通快递多久到，运费怎么算？", "偏远地区普通快递可能需要 7 个工作日，配送附加费为 8 元。", ["偏远地区普通快递可能需要 7 个工作日", "偏远地区附加费为 8 元"], ["shipping#1", "delivery_price#1"], "multi-document", "hard"),
]


def build_cases() -> list[TestCase]:
    chunks = {}
    for document in DEMO_CORPUS:
        for index, text in enumerate(document["chunks"], start=1):
            chunks[f"{document['document_id']}#{index}"] = {
                "document_id": document["document_id"],
                "version": document["version"],
                "text": text,
            }
    cases = []
    for (
        key,
        question,
        answer,
        claims,
        chunk_ids,
        category,
        difficulty,
    ) in CASES:
        answerable = bool(chunk_ids)
        evidence = [
            RelevantEvidence(
                locator=EvidenceLocator(
                    document_id=chunks[chunk_id]["document_id"],
                    document_version=chunks[chunk_id]["version"],
                    chunk_id=chunk_id,
                    quote=chunks[chunk_id]["text"],
                ),
                relevance_grade=2,
            )
            for chunk_id in chunk_ids
        ]
        cases.append(
            TestCase(
                id=str(uuid5(NAMESPACE_URL, f"evalhub:rag-candidate:{key}")),
                case_key=key,
                case_type=CaseType.RAG,
                target_input=TargetInput(query=question),
                evaluation_context=EvaluationContext(
                    expected=RagExpected(
                        answer=answer,
                        answer_claims=claims,
                        gold_contexts=[
                            chunks[chunk_id]["text"] for chunk_id in chunk_ids
                        ],
                        evidence=evidence,
                        answerable=answerable,
                        should_refuse=not answerable,
                        required_citations=chunk_ids,
                    )
                ),
                metadata={
                    "reviewStatus": "UNREVIEWED_CANDIDATE",
                    "source": "synthetic-seed-authored",
                    "sourceRevision": "2026.12",
                    "category": category,
                    "difficulty": difficulty,
                    "tags": [category, "rag", "candidate"],
                },
            )
        )
    return cases


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        default="data/rag_golden_candidate.jsonl",
    )
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        case.model_dump_json(by_alias=True)
        for case in build_cases()
    ]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(lines)} candidate cases to {output}")


if __name__ == "__main__":
    main()
