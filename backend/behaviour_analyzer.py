from datetime import datetime
import statistics
from collections import defaultdict

def analyze_behaviour(transactions, history_info, opening_balance=None):
    if not transactions:
        return {}

    def parse_dt(ts):
        return datetime.fromisoformat(ts)

    # 1. BASIC TRANSACTION STATISTICS
    total_count = len(transactions)
    credits = [t for t in transactions if t['type'] == 'CREDIT']
    debits = [t for t in transactions if t['type'] == 'DEBIT']

    credit_amounts = [t['amount'] for t in credits]
    debit_amounts = [t['amount'] for t in debits]

    stats = {
        "total_transaction_count": total_count,
        "total_credit_count": len(credits),
        "total_debit_count": len(debits),
        "total_credit_amount": sum(credit_amounts),
        "total_debit_amount": sum(debit_amounts),
        "average_credit_amount": round(statistics.mean(credit_amounts), 2) if credit_amounts else 0.0,
        "average_debit_amount": round(statistics.mean(debit_amounts), 2) if debit_amounts else 0.0,
        "maximum_credit": max(credit_amounts) if credit_amounts else 0.0,
        "maximum_debit": max(debit_amounts) if debit_amounts else 0.0,
        "minimum_credit": min(credit_amounts) if credit_amounts else 0.0,
        "minimum_debit": min(debit_amounts) if debit_amounts else 0.0,
    }
    if opening_balance is not None:
        stats["opening_balance"] = opening_balance

    # 2. TIMING BEHAVIOUR
    time_gaps_hours = []
    for i in range(1, len(transactions)):
        gap = (parse_dt(transactions[i]['timestamp']) - parse_dt(transactions[i-1]['timestamp'])).total_seconds() / 3600.0
        time_gaps_hours.append(gap)

    tx_within_24h = set()
    tx_within_48h = set()
    for i, c_tx in enumerate(transactions):
        if c_tx['type'] == 'CREDIT':
            c_time = parse_dt(c_tx['timestamp'])
            for j in range(i+1, len(transactions)):
                d_time = parse_dt(transactions[j]['timestamp'])
                diff_hours = (d_time - c_time).total_seconds() / 3600.0
                if diff_hours <= 24:
                    tx_within_24h.add(j)
                if diff_hours <= 48:
                    tx_within_48h.add(j)
                if diff_hours > 48:
                    break

    timing_features = {
        "average_time_gap_hours": round(statistics.mean(time_gaps_hours), 2) if time_gaps_hours else 0.0,
        "median_time_gap_hours": round(statistics.median(time_gaps_hours), 2) if time_gaps_hours else 0.0,
        "transactions_within_24h_of_credit": len(tx_within_24h),
        "transactions_within_48h_of_credit": len(tx_within_48h)
    }

    # 3. CREDIT -> DEBIT FLOW
    credit_debit_flow = []
    for i, c_tx in enumerate(transactions):
        if c_tx['type'] != 'CREDIT':
            continue
            
        c_time = parse_dt(c_tx['timestamp'])
        subsequent_debits_24h = []
        subsequent_debits_48h = []
        
        if i > 0:
            balance_before = transactions[i-1]['balance']
        elif opening_balance is not None:
            balance_before = opening_balance
        else:
            balance_before = 0.0
        
        for j in range(i+1, len(transactions)):
            next_tx = transactions[j]
            diff_hours = (parse_dt(next_tx['timestamp']) - c_time).total_seconds() / 3600.0
            if diff_hours > 48:
                break
            if next_tx['type'] == 'DEBIT':
                if diff_hours <= 24:
                    subsequent_debits_24h.append(next_tx)
                if diff_hours <= 48:
                    subsequent_debits_48h.append(next_tx)

        total_debit_24h = sum(d['amount'] for d in subsequent_debits_24h)
        total_debit_48h = sum(d['amount'] for d in subsequent_debits_48h)
        
        num_debits_48h = len(subsequent_debits_48h)
        if num_debits_48h > 0:
            last_debit_time = parse_dt(subsequent_debits_48h[-1]['timestamp'])
            time_taken_hours = (last_debit_time - c_time).total_seconds() / 3600.0
        else:
            time_taken_hours = 0.0
        
        balance_after_48h = c_tx['balance']
        if subsequent_debits_48h:
            balance_after_48h = subsequent_debits_48h[-1]['balance']
            
        debits_ratio = (total_debit_48h / c_tx['amount'] * 100) if c_tx['amount'] > 0 else 0.0
        
        status = "neutral"
        if total_debit_48h > 0:
            if 80 <= debits_ratio <= 105:
                status = "potential_pass_through"
            else:
                status = "not_explainable_by_credit"
                
        diff_from_pre_credit = balance_after_48h - balance_before
        
        flow_record = {
            "credit_timestamp": c_tx['timestamp'],
            "credit_amount": c_tx['amount'],
            "cumulative_debits": total_debit_48h,
            "balance_before_credit": balance_before,
            "balance_after_credit": c_tx['balance'],
            "balance_after_flow": balance_after_48h,
            "difference_from_pre_credit_balance": round(diff_from_pre_credit, 2),
            "number_of_debits": num_debits_48h,
            "time_taken_hours": round(time_taken_hours, 2),
            "status": status
        }
        
        if status == "potential_pass_through":
            flow_record["debit_to_credit_ratio"] = round(debits_ratio, 2)
            
        credit_debit_flow.append(flow_record)

    # 4. REPEATED AMOUNT BEHAVIOUR
    amount_counts = defaultdict(list)
    for tx in transactions:
        amount_counts[tx['amount']].append(tx)
        
    repeated_amounts = []
    for amount, txs in amount_counts.items():
        if len(txs) > 1:
            repeated_amounts.append({
                "amount": amount,
                "occurrence_count": len(txs),
                "type": txs[0]['type'],
                "timestamps": [t['timestamp'] for t in txs]
            })

    # 5. BALANCE BEHAVIOUR
    balances = [t['balance'] for t in transactions]
    balance_after_credits = [transactions[i]['balance'] for i, t in enumerate(transactions) if t['type'] == 'CREDIT']
    balance_after_debits = [transactions[i]['balance'] for i, t in enumerate(transactions) if t['type'] == 'DEBIT']

    returns_to_pre_credit = 0
    for flow in credit_debit_flow:
        pre_bal = flow["balance_before_credit"]
        post_bal = flow["balance_after_flow"]
        # If it returns to within 10% of the pre-credit balance
        if pre_bal > 0 and abs(post_bal - pre_bal) / pre_bal < 0.1:
            returns_to_pre_credit += 1
        elif pre_bal == 0 and post_bal == 0:
            returns_to_pre_credit += 1

    balance_features = {
        "average_balance": round(statistics.mean(balances), 2) if balances else 0.0,
        "minimum_balance": min(balances) if balances else 0.0,
        "maximum_balance": max(balances) if balances else 0.0,
        "balance_range": round((max(balances) - min(balances)), 2) if balances else 0.0,
        "average_balance_after_credits": round(statistics.mean(balance_after_credits), 2) if balance_after_credits else 0.0,
        "average_balance_after_debits": round(statistics.mean(balance_after_debits), 2) if balance_after_debits else 0.0,
        "times_returned_near_pre_credit_balance": returns_to_pre_credit
    }

    # 6. MONTHLY AGGREGATION
    monthly_data = defaultdict(lambda: {"credits": [], "debits": [], "balances": [], "count": 0})
    for tx in transactions:
        month_key = tx['timestamp'][:7] # YYYY-MM
        monthly_data[month_key]["count"] += 1
        monthly_data[month_key]["balances"].append(tx['balance'])
        if tx['type'] == 'CREDIT':
            monthly_data[month_key]["credits"].append(tx['amount'])
        else:
            monthly_data[month_key]["debits"].append(tx['amount'])

    monthly_features = []
    for month, data in sorted(monthly_data.items()):
        monthly_features.append({
            "month": month,
            "transaction_count": data["count"],
            "credit_count": len(data["credits"]),
            "debit_count": len(data["debits"]),
            "total_credits": sum(data["credits"]),
            "total_debits": sum(data["debits"]),
            "average_credit": round(statistics.mean(data["credits"]), 2) if data["credits"] else 0.0,
            "average_debit": round(statistics.mean(data["debits"]), 2) if data["debits"] else 0.0,
            "month_end_balance": data["balances"][-1] if data["balances"] else 0.0
        })

    # 7. HISTORY SUFFICIENCY
    months = history_info.get("calendar_months_covered", 0) if history_info and "calendar_months_covered" in history_info else 0
    sufficiency = "insufficient"
    if months >= 2:
        sufficiency = "multiple_months"
    elif months == 1:
        sufficiency = "limited_evidence"

    history_sufficiency = {
        "calendar_months_covered": months,
        "days_covered": history_info.get("days_covered", 0) if history_info and "days_covered" in history_info else 0,
        "status": sufficiency
    }

    return {
        "transaction_statistics": stats,
        "timing_features": timing_features,
        "credit_debit_flow_features": credit_debit_flow,
        "repeated_amount_features": repeated_amounts,
        "balance_features": balance_features,
        "monthly_features": monthly_features,
        "history_sufficiency": history_sufficiency
    }
