# Import the client from your local directory 
# (assuming the file you shared is saved as `client.py` inside an `api_client` folder)
from api_client.client import GameClient

# Setup your configuration
BASE_URL = "https://bladerunner.reef.pl/"  # Replace with the actual URL
TOKEN = "QIt6rrWOb50sryrmBrAiAPl5Zvol4jzNrJBFQLN-FhY"
STAGE_ID = 3  # Note: your class type hint specifies 'stage: int'

def main():
    # Initialize the client using the `with` context manager
    with GameClient(base_url=BASE_URL, token=TOKEN) as client:
        
        print("Fetching stages...")
        try:
            # 1. Get all stages
            stages_data = client.get_stages()
            # Because of your models, you can likely access data via attributes:
            # print(stages_data.stages) 
            print(stages_data)
            
            print(f"\nFetching capabilities for Stage {STAGE_ID}...")
            # 2. Get stage capabilities
            capabilities = client.get_stage_capabilities(stage=STAGE_ID)
            print(capabilities)

            print(f"\nRequesting next task for Stage {STAGE_ID}...")
            # 3. Request a task
            task_response = client.request_next_task(stage=STAGE_ID)
            print(task_response)

        except Exception as e:
            print(f"An API error occurred: {e}")

if __name__ == "__main__":
    main()