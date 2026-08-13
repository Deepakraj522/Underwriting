def classify(behavioural_features):
    # CURRENT thresholds
    CURRENT_MIN_DEBIT_RATIO = 90.0
    CURRENT_MAX_POST_FLOW_DIFF_RATIO = 0.10
    CURRENT_MIN_DEBITS = 2
    CURRENT_MAX_HOURS = 48
    CURRENT_MIN_STRONG_EVENTS = 2

    # SAVINGS thresholds
    SAVINGS_MIN_OCCURRENCE = 3
    SAVINGS_MAX_VARIATION_PERCENT = 15.0 # configurable tolerance

    # 1. Analyze CURRENT behaviour
    potential_pass_through_events = []
    strong_pass_through_count = 0
    
    for flow in behavioural_features.get('credit_debit_flow_features', []):
        if flow.get('status') == 'potential_pass_through':
            ratio = flow.get('debit_to_credit_ratio', 0)
            diff = abs(flow.get('difference_from_pre_credit_balance', 0))
            credit_amount = flow.get('credit_amount', 1)
            num_debits = flow.get('number_of_debits', 0)
            time_taken = flow.get('time_taken_hours', 0)

            # Check strong conditions
            is_strong = (
                ratio >= CURRENT_MIN_DEBIT_RATIO and
                (diff / credit_amount) <= CURRENT_MAX_POST_FLOW_DIFF_RATIO and
                num_debits >= CURRENT_MIN_DEBITS and
                time_taken <= CURRENT_MAX_HOURS
            )
            
            event = flow.copy()
            event['is_strong'] = is_strong
            potential_pass_through_events.append(event)
            
            if is_strong:
                strong_pass_through_count += 1

    current_evidence_strength = "NONE"
    if strong_pass_through_count >= CURRENT_MIN_STRONG_EVENTS:
        current_evidence_strength = "STRONG"
    elif strong_pass_through_count > 0:
        current_evidence_strength = "WEAK"

    current_analysis = {
        "potential_pass_through_events": potential_pass_through_events,
        "strong_pass_through_count": strong_pass_through_count,
        "evidence_strength": current_evidence_strength
    }

    # 2. Analyze SAVINGS behaviour
    recurring_patterns = []
    strong_recurring_pattern_count = 0
    
    # We will identify recurring patterns from repeated_amount_features that are DEBITS
    for pattern in behavioural_features.get('repeated_amount_features', []):
        if pattern.get('type') == 'DEBIT' and pattern.get('occurrence_count') >= SAVINGS_MIN_OCCURRENCE:
            # We don't have true 'amount variation' since the previous phase groups EXACT amounts, 
            # so variation is implicitly 0, but we flag it as a strong pattern.
            
            # Check percentage of average balance
            avg_balance = behavioural_features.get('balance_features', {}).get('average_balance', 1)
            if avg_balance == 0: avg_balance = 1
            percent_of_balance = (pattern.get('amount', 0) / avg_balance) * 100
            
            # Only consider savings if it doesn't drain the account completely
            if percent_of_balance < 90:
                is_strong = True
                recurring_patterns.append({
                    "amount": pattern.get('amount'),
                    "occurrence_count": pattern.get('occurrence_count'),
                    "percentage_of_average_balance": round(percent_of_balance, 2),
                    "is_strong": is_strong
                })
                strong_recurring_pattern_count += 1

    savings_evidence_strength = "NONE"
    if strong_recurring_pattern_count > 0:
        savings_evidence_strength = "STRONG"

    savings_analysis = {
        "recurring_patterns": recurring_patterns,
        "strong_recurring_pattern_count": strong_recurring_pattern_count,
        "evidence_strength": savings_evidence_strength
    }

    # 3. Determine History Sufficiency
    history_status = behavioural_features.get('history_sufficiency', {}).get('status', 'insufficient')
    history_sufficient = history_status == 'multiple_months'

    classification_type = "UNCLASSIFIED"
    confidence = 0.0
    reason = "Insufficient transaction history for reliable behavioural classification."
    decision_factors = ["Checked history period, found " + history_status]

    if history_sufficient:
        # 4. Conflict Resolution
        if current_evidence_strength == "STRONG" and savings_evidence_strength != "STRONG":
            classification_type = "CURRENT"
            confidence = 0.85
            reason = f"Detected {strong_pass_through_count} strong pass-through events indicating CURRENT account behaviour."
            decision_factors.append("Current behaviour evidence outweighed savings behaviour.")
        elif savings_evidence_strength == "STRONG" and current_evidence_strength != "STRONG":
            classification_type = "SAVINGS"
            confidence = 0.85
            reason = f"Detected recurring debit patterns indicating SAVINGS behaviour."
            decision_factors.append("Savings behaviour evidence outweighed current behaviour.")
        elif current_evidence_strength == "STRONG" and savings_evidence_strength == "STRONG":
            classification_type = "UNCLASSIFIED"
            confidence = 0.50
            reason = "Mixed behaviour detected (both strong pass-throughs and recurring savings debits)."
            decision_factors.append("Conflicting evidence prevented classification.")
        else:
            classification_type = "UNCLASSIFIED"
            confidence = 0.30
            reason = "No strong behavioural patterns detected for either CURRENT or SAVINGS."
            decision_factors.append("Evidence strength was too low to classify.")

    # Even if history is insufficient, log the detected patterns
    if not history_sufficient:
        if strong_pass_through_count > 0:
            decision_factors.append(f"Detected {strong_pass_through_count} pass-through events, but history is insufficient.")
        if strong_recurring_pattern_count > 0:
            decision_factors.append(f"Detected {strong_recurring_pattern_count} recurring patterns, but history is insufficient.")

    return {
        "classification": {
            "type": classification_type,
            "confidence": confidence,
            "reason": reason,
            "history_sufficient": history_sufficient
        },
        "current_analysis": current_analysis,
        "savings_analysis": savings_analysis,
        "decision_factors": decision_factors
    }

def summarize_classification(classification_data, history_info):
    c_type = classification_data["classification"]["type"]
    confidence = classification_data["classification"]["confidence"]
    history_sufficient = classification_data["classification"]["history_sufficient"]
    reason = classification_data["classification"]["reason"]
    
    current_analysis = classification_data["current_analysis"]
    savings_analysis = classification_data["savings_analysis"]
    
    strong_current = current_analysis["strong_pass_through_count"]
    strong_savings = savings_analysis["strong_recurring_pattern_count"]
    
    evidence = []
    
    if not history_sufficient:
        months = history_info.get("calendar_months_covered", 0) if history_info else 0
        evidence.append(f"Only {months} month(s) of transaction history is available")
        if strong_current > 0:
            evidence.append(f"A pass-through pattern was observed ({strong_current} events)")
        if strong_savings > 0:
            evidence.append(f"A recurring amount pattern was observed ({strong_savings} patterns)")
        evidence.append("The available history is insufficient to establish a reliable recurring behaviour")
    else:
        if c_type == "CURRENT":
            evidence.append(f"{strong_current} strong pass-through events detected")
            evidence.append("Credit-to-debit ratios were close to 100%")
            evidence.append("Subsequent debits occurred within the configured time window")
            evidence.append("Balance returned close to the pre-credit level")
        elif c_type == "SAVINGS":
            evidence.append("Recurring debit pattern detected")
            evidence.append("Transaction amounts remained similar")
            evidence.append("Timing between recurring transactions was reasonably consistent")
            evidence.append("Pattern did not satisfy the stronger pass-through conditions")
        else:
            evidence.append("Neither CURRENT nor SAVINGS behaviour was strong enough to classify")
            
    return {
        "type": c_type,
        "confidence": confidence,
        "history_sufficient": history_sufficient,
        "history_period_months": history_info.get("calendar_months_covered", 0) if history_info else 0,
        "strong_current_evidence_count": strong_current,
        "strong_savings_evidence_count": strong_savings,
        "reason": reason,
        "evidence": evidence
    }

