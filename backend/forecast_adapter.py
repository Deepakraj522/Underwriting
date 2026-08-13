def build_forecast_features(phase5_result: dict) -> dict:
    """
    Adapter to convert the complete Phase 5 result into the exact 12 features
    expected by the forecasting model.
    """
    
    # 1. Validate top-level keys
    if "classification_result" not in phase5_result:
        raise ValueError("Missing 'classification_result' in Phase 5 output")
    if "behavioural_features" not in phase5_result:
        raise ValueError("Missing 'behavioural_features' in Phase 5 output")
        
    beh = phase5_result["behavioural_features"]
    cls_res = phase5_result["classification_result"]
    
    # Validate inner categories
    if "transaction_statistics" not in beh:
        raise ValueError("Missing 'transaction_statistics' in behavioural_features")
    if "balance_features" not in beh:
        raise ValueError("Missing 'balance_features' in behavioural_features")
    if "monthly_features" not in beh or not beh["monthly_features"]:
        raise ValueError("Missing or empty 'monthly_features' in behavioural_features")
        
    stats = beh["transaction_statistics"]
    balance = beh["balance_features"]
    monthly = beh["monthly_features"]
    repeated = beh.get("repeated_amount_features", [])
    
    # 2. Extract monthly values (use the most recent month, which is the last one in the sorted list)
    recent_month = monthly[-1]
    
    # Ensure required monthly fields exist (all 12 model features should derive from the same month scope)
    for field in ["total_credits", "total_debits", "average_credit", "average_debit",
                   "transaction_count", "credit_count", "debit_count", "month_end_balance"]:
        if field not in recent_month:
            raise ValueError(f"Missing '{field}' in recent month data")
            
    # Ensure required balance fields exist
    if "average_balance" not in balance:
        raise ValueError("Missing 'average_balance' in balance_features")
        
    # 3. Process recurring debit amount
    recurring_debit_amount = 0.0
    debit_patterns = [p for p in repeated if p.get("type") == "DEBIT"]
    if debit_patterns:
        # Pick the strongest pattern (e.g., highest occurrence count)
        best_pattern = max(debit_patterns, key=lambda x: x.get("occurrence_count", 0))
        recurring_debit_amount = best_pattern.get("amount", 0.0)
        
    # 4. Map Classification to dummy variables
    c_type = cls_res.get("type", "UNCLASSIFIED")
    classification_current = 1 if c_type == "CURRENT" else 0
    classification_savings = 1 if c_type == "SAVINGS" else 0
    
    # 5. Build final dictionary — all transaction-level features are scoped to the most recent month
    features = {
        "total_credits": float(recent_month["total_credits"]),
        "total_debits": float(recent_month["total_debits"]),
        "average_credit": float(recent_month["average_credit"]),
        "average_debit": float(recent_month["average_debit"]),
        "transaction_count": int(recent_month["transaction_count"]),
        "credit_count": int(recent_month["credit_count"]),
        "debit_count": int(recent_month["debit_count"]),
        "average_balance": float(balance["average_balance"]),
        "month_end_balance": float(recent_month["month_end_balance"]),
        "recurring_debit_amount": float(recurring_debit_amount),
        "classification_current": classification_current,
        "classification_savings": classification_savings
    }
    
    return features
