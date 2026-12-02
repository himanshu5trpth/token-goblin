"""Rebuild transparent, hand-authored examples and illustrative demo data."""
import json
from pathlib import Path

from token_goblin.engine import Case, score, summarize
from token_goblin.optimize import prompts

ROOT = Path(__file__).resolve().parents[1]


def main():
    labels = ["billing", "technical", "account"]
    tickets = [
        ("I was charged twice for one order.", "billing"),
        ("The app crashes every time I upload a photo.", "technical"),
        ("Please update the email address on my profile.", "account"),
        ("My invoice shows an unexpected annual fee.", "billing"),
        ("I forgot my password and need to reset it.", "account"),
        ("Video playback freezes after ten seconds.", "technical"),
        ("I need a receipt for my last payment.", "billing"),
        ("How do I delete my profile?", "account"),
        ("The export button gives a 500 error.", "technical"),
        ("The payment went through but the invoice amount is wrong.", "billing"),
    ]
    rows = [{"id": f"ticket-{i+1:02}", "mode": "compact", "question": q, "labels": labels, "expected": answer}
            for i, (q, answer) in enumerate(tickets)]
    filler = [f"{title}\n{body}" for title, body in [
        ("Shipping", "Standard shipping takes five working days. Express shipping takes two."),
        ("Office hours", "Our office opens at nine and closes at five on working days."),
        ("Packaging", "Orders arrive in recycled cardboard boxes with paper cushioning."),
        ("Colors", "Products come in blue, green, black and white depending on stock."),
        ("Maintenance", "Wipe the product with a dry cloth. Store it indoors."),
        ("Newsletter", "The monthly newsletter includes product news and staff interviews."),
        ("Careers", "Open positions appear on the careers page each Friday."),
        ("Gift wrapping", "Gift wrapping includes plain paper and a handwritten message."),
    ]]
    policies = [
        ("refund", "Refund policy\nRefund requests must arrive within 30 days of delivery.",
         "What is the refund deadline and does it apply to final sale items?",
         "Exception\nFinal sale items are ineligible for a refund.", [["30 days"], ["final sale"], ["ineligible", "not eligible", "non-refundable", "cannot", "no refund"]]),
        ("warranty", "Warranty\nThe warranty lasts 12 months from purchase.",
         "How long is the warranty and is water damage covered?",
         "Exception\nWater damage is excluded from warranty coverage.", [["12 months", "one year"], ["water"], ["excluded", "not covered", "does not cover"]]),
        ("cancel", "Cancellation\nCustomers may cancel up to 48 hours before the booking.",
         "When can I cancel a booking and can I cancel a prepaid booking?",
         "Exception\nPrepaid bookings cannot be canceled.", [["48 hours"], ["prepaid"], ["cannot", "not", "non-cancel"]]),
        ("support", "Support\nStandard support replies within 24 hours.",
         "When does standard support reply and what about holidays?",
         "Exception\nDuring public holidays support replies within 72 hours.", [["24 hours"], ["72 hours"]]),
        ("storage", "Storage\nFree accounts receive 5 GB of storage.",
         "How much storage does a free account get and do attachments count?",
         "Exception\nAttachments count toward the storage allowance.", [["5 gb", "5gb"], ["attachments"], ["count"]]),
    ]
    for round_index in range(2):
        for name, policy, question, exception, required in policies:
            context = "\n\n".join([policy, *filler, exception])
            if round_index:
                context = "\n\n".join([*filler[:4], policy, *filler[4:], exception])
            rows.append({"id": f"policy-{name}-{round_index+1}", "mode": "context", "question": question,
                         "context": context, "required": required, "keep": 1})
    for path in [ROOT / "examples/cases.json", ROOT / "src/token_goblin/data/cases.json"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    # These counts deliberately illustrate the UI. They are synthetic, not a benchmark.
    examples = []
    for row, before_text, after_text, counts in [
        (rows[0], "The correct label is billing because the customer was charged twice.", "billing", (55, 15, 61, 1)),
        (rows[10], "Refunds within 30 days. Final sale items are ineligible.", "Refunds within 30 days.", (330, 14, 175, 7)),
    ]:
        case = Case(**row)
        before, after, change = prompts(case)
        result = {"id": case.id, "mode": case.mode, "prompts": {"baseline": before, "optimized": after},
                  "change": change, "expected": case.expected, "required": case.required,
                  "scorer": "label extraction" if case.mode == "compact" else "required substrings"}
        for side, text, input_count, output_count in [
            ("baseline", before_text, counts[0], counts[1]), ("optimized", after_text, counts[2], counts[3])]:
            response = {"text": text, "input_tokens": input_count, "output_tokens": output_count,
                        "complete": True, "error": None, "finish_reason": "stop"}
            response["correct"] = score(case, response)
            result[side] = response
        examples.append(result)
    report = {"source": "Illustrative offline demo · synthetic counts", "model": "demo fixture",
              "results": examples, "summary": summarize(examples)}
    (ROOT / "src/token_goblin/data/demo.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
