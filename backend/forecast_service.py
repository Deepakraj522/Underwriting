import os
import json
import joblib

# Determine the absolute paths to the model artifacts based on this file's location
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, 'forecast_model.pkl')
METADATA_PATH = os.path.join(BASE_DIR, 'forecast_model_metadata.json')

# Load the trained model and its metadata once when the module is imported.
# This keeps it independent, reusable by Flask, and fast for multiple requests.
try:
    model = joblib.load(MODEL_PATH)
    with open(METADATA_PATH, 'r') as f:
        metadata = json.load(f)
        # Ensure we have the exact ordered list of required features
        required_features = metadata.get('features', [])
except Exception as e:
    raise RuntimeError(f"Failed to load forecasting model or metadata: {e}")

def predict_next_month(features: dict) -> float:
    """
    Predicts the next_month_total_credit using the pre-trained model.
    
    Args:
        features (dict): A dictionary mapping feature names to their numeric values.
        
    Returns:
        float: The predicted next_month_total_credit.
        
    Raises:
        ValueError: If any required feature is missing from the input dictionary.
    """
    # 1. Validate that all required features exist in the provided input dictionary
    missing_features = [feat for feat in required_features if feat not in features]
    if missing_features:
        raise ValueError(f"Missing required model features for prediction: {missing_features}")
    
    # 2. Build the model input in the exact feature order defined by the metadata
    ordered_input = [features[feat] for feat in required_features]
    
    # 3. Call model.predict() passing a 2D array (list of lists) as expected by scikit-learn
    prediction = model.predict([ordered_input])
    
    # 4. Return the predicted next_month_total_credit as a numeric value
    return float(prediction[0])
