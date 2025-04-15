import vertexai
from vertexai.preview import reasoning_engines
import os
from google.cloud import aiplatform
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from google_credentials import get_credentials

def init_vertex_ai():
    """
    Initialize the Vertex AI client with project and location settings.
    """
    try:
        print(f"Initializing Vertex AI with project: {GOOGLE_PROJECT_ID}, location: {GOOGLE_LOCATION}")
        
        # Check if credentials file exists
        if not os.path.exists('google_credentials.py'):
            print("Error: google_credentials.py file not found")
            return False
            
        credentials = get_credentials()
        print("Successfully obtained credentials")
        
        # Initialize Vertex AI
        vertexai.init(
            project=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            credentials=credentials
        )
        print("Successfully initialized Vertex AI")
        return True
    except Exception as e:
        print(f"Failed to initialize Vertex AI: {str(e)}")
        return False

def main():
    """
    Main function to demonstrate Google AI SDK functionality.
    """
    try:
        print("Starting Google AI SDK test...")
        
        # Check if required environment variables are set
        if not GOOGLE_PROJECT_ID or not GOOGLE_LOCATION:
            print("Error: GOOGLE_PROJECT_ID or GOOGLE_LOCATION not set in config")
            return False
            
        # Initialize Vertex AI
        if not init_vertex_ai():
            print("Failed to initialize Vertex AI, exiting...")
            return False
        
        # List all available reasoning engines
        print("Listing all available reasoning engines:")
        engines = reasoning_engines.ReasoningEngine.list()
        
        if not engines:
            print("No reasoning engines found")
            return False
            
        print(f"Found {len(engines)} reasoning engines:")
        for engine in engines:
            print(f"\nEngine ID: {engine.name}")
            print(f"Display Name: {engine.display_name}")
            print(f"Location: {engine.location}")
            print(f"Project: {engine.project}")
            
            # Create a new instance of the reasoning engine
            try:
                print("\nCreating reasoning engine instance...")
                reasoning_engine = reasoning_engines.ReasoningEngine(
                    reasoning_engine_name=engine.name
                )
                
                # Get operation schemas
                print("\nGetting operation schemas...")
                try:
                    schemas = reasoning_engine.operation_schemas
                    print(f"Operation schemas: {schemas}")
                except Exception as e:
                    print(f"Failed to get operation schemas: {str(e)}")
                
                # Create a session
                print("\nCreating a new session...")
                try:
                    session = reasoning_engine.create_session()
                    print(f"Session created: {session.name}")
                    
                    # Try to query the engine using the session
                    print("\nAttempting to query the engine using session...")
                    try:
                        response = session.query(
                            query="What is the purpose of this reasoning engine?",
                            parameters={}
                        )
                        print(f"Query response: {response}")
                    except Exception as e:
                        print(f"Query failed: {str(e)}")
                    
                    # Clean up the session
                    print("\nCleaning up session...")
                    session.delete()
                    print("Session deleted")
                    
                except Exception as e:
                    print(f"Failed to create or use session: {str(e)}")
                
                # Get engine details
                print("\nGetting engine details...")
                print(f"Create time: {reasoning_engine.create_time}")
                print(f"Update time: {reasoning_engine.update_time}")
                print(f"Resource name: {reasoning_engine.resource_name}")
                
            except Exception as e:
                print(f"Failed to use reasoning engine: {str(e)}")
        
        return True
    except Exception as e:
        print(f"Error in Google AI SDK: {str(e)}")
        return False

if __name__ == "__main__":
    print("Starting script...")
    main()
    print("Script finished.")
