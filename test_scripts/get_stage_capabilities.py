import requests

def get_stage_capabilities(base_url: str, stage: str, auth_token: str = None):
    """
    Fetches the capabilities and new actions for a specific stage.
    
    Args:
        base_url (str): The root URL of the API (e.g., 'https://api.example.com').
        stage (str): The specific stage identifier to fetch.
        auth_token (str, optional): Bearer token if the API requires authentication.
        
    Returns:
        dict: The JSON response containing stage capabilities, or None if it fails.
    """
    # Dynamically inject the {stage} variable into the endpoint URL using f-strings
    url = f"{base_url}/api/stage/{stage}/capabilities"
    
    # Standard headers expecting a JSON response
    headers = {
        "Accept": "application/json"
    }
    
    # Add authentication header if a token is provided
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    try:
        # Execute the GET request
        response = requests.get(url, headers=headers)
        
        # Automatically raise an exception for 4xx or 5xx status codes
        response.raise_for_status()
        
        # Parse and return the JSON response payload
        return response.json()
        
    except requests.exceptions.HTTPError as http_err:
        print(f"HTTP error occurred: {http_err}")
        print(f"Response body: {response.text}")
    except requests.exceptions.ConnectionError as conn_err:
        print(f"Connection error occurred: {conn_err}")
    except requests.exceptions.Timeout as timeout_err:
        print(f"Timeout error occurred: {timeout_err}")
    except Exception as err:
        print(f"An unexpected error occurred: {err}")
        
    return None

# ==========================================
# Example Usage
# ==========================================
if __name__ == "__main__":
    # Replace these variables with your actual environment details
    API_BASE_URL = "https://bladerunner.reef.pl"
    TARGET_STAGE = "STAGE 3"  # e.g., 'dev', 'staging', 'production', or an ID
    TOKEN = "QIt6rrWOb50sryrmBrAiAPl5Zvol4jzNrJBFQLN-FhY"

    print(f"Fetching capabilities for stage: {TARGET_STAGE}...")
    
    capabilities_data = get_stage_capabilities(
        base_url=API_BASE_URL, 
        stage=TARGET_STAGE, 
        auth_token=TOKEN
    )

    if capabilities_data:
        print("\nSuccess! Stage Capabilities Data:")
        print(capabilities_data)