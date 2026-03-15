import logging
import requests
import time

from googleapiclient.discovery import build
from google.api_core import exceptions as google_exceptions
from google.cloud import secretmanager
from google.oauth2 import service_account
from requests.exceptions import RequestException
from typing import Dict, Optional

# Configure logging with more detailed format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Constants
SECRET_NAMES: Dict[str, str] = {
    "CLIENT_ID": "amazon_client_id",
    "CLIENT_SECRET": "amazon_client_secret",
    "REFRESH_TOKEN": "amazon_refresh_token_{location}",
    "SERVICE_ACCOUNT": "tech_service_account"
}

API_PARAMS: Dict[str, Dict[str, str]] = {
    "us": {
        "api_url": "https://advertising-api.amazon.com",
        "auth_grant_url": "https://www.amazon.com/ap/oa",
        "token_url": "https://api.amazon.com/auth/o2/token",
        "scope": "advertising::campaign_management" 
    },
    "eu": {
        "api_url": "https://advertising-api-eu.amazon.com",
        "auth_grant_url": "https://eu.account.amazon.com/ap/oa",
        "token_url": "https://api.amazon.co.uk/auth/o2/token",
        "scope": "advertising::campaign_management" 
    },
    "fe": {
        "api_url": "https://advertising-api-fe.amazon.com",
        "auth_grant_url": "https://apac.account.amazon.com/ap/oa",
        "token_url": "https://api.amazon.co.jp/auth/o2/token",
        "scope": "advertising::campaign_management" 
    }
}

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets"
]


class SecretManager:
    def __init__(self, google_project_id: str = "patrickscriptproject") -> None:
        self.google_project_id = google_project_id

    def access_secret_version(self, secret_id: str, version_id: str = "latest") -> str:
        """
        Access the value of a secret stored in Secret Manager.

        Args:
            secret_id: The ID of the secret to access
            version_id: The version of the secret to access (default: "latest")

        Returns:
            str: The secret value

        Raises:
            google_exceptions.NotFound: If the secret doesn't exist
            google_exceptions.PermissionDenied: If access is denied
            Exception: For other unexpected errors
        """
        try:
            client = secretmanager.SecretManagerServiceClient()
            name = f"projects/{self.google_project_id}/secrets/{secret_id}/versions/{version_id}"
            logger.debug(f"Attempting to access secret: {secret_id}")
            response = client.access_secret_version(request={"name": name})

            return response.payload.data.decode("UTF-8")
        except google_exceptions.NotFound as e:
            logger.error(f"Secret {secret_id} not found: {str(e)}")
            raise
        except google_exceptions.PermissionDenied as e:
            logger.error(f"Permission denied to access secret {secret_id}: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error accessing secret {secret_id}: {str(e)}")
            raise


class AmazonConfig(SecretManager):
    """
    Configuration class for Amazon Advertising API.
    Handles authentication and API parameters for different regions.
    """
    VALID_LOCATIONS: set[str] = {"us", "eu", "fe"}

    AMAZON_API_URL = "https://advertising-api{location}.amazon.com"
    AMAZON_SCOPE = "advertising::campaign_management"
    AMAZON_AUTH_GRANT_URL = "https://{domain}amazon.com/ap/oa"
    AMAZON_TOKEN_URL = "https://api.amazon{domain}/auth/o2/token"
    _token_cache: Dict[str, Dict[str, float | str]] = {}

    def __init__(self, location: str) -> None:
        """
        Initialize Config with the specified location.

        Args:
            location: The region code ('us' or 'eu')

        Raises:
            ValueError: If location is not 'us' or 'eu'
        """
        super().__init__()
        self.location = location.lower()

        if self.location not in self.VALID_LOCATIONS:
            raise ValueError(f"Invalid location: {location}. Must be one of {self.VALID_LOCATIONS}")
        
        self.api_params: Dict[str, str] = API_PARAMS[self.location]
        self.access_token: str = self.get_amazon_token()
        self.api_url = AmazonConfig.AMAZON_API_URL.format(location= "-eu" if location == "eu" else "-fe" if location =="fe" else "")

        self.headers = {
            "Amazon-Advertising-API-ClientId": self.access_secret_version(SECRET_NAMES["CLIENT_ID"]),
            "Authorization": f"Bearer {self.access_token}",
        }
    
    def get_amazon_token(self) -> str:
        """
        Retrieve a new access token using the refresh token.

        Returns:
            str: The access token

        Raises:
            RequestException: If the API request fails
            ValueError: If the response doesn't contain an access token
        """
        try:
            cached = self._token_cache.get(self.location)
            if cached:
                expires_at = float(cached.get("expires_at", 0))
                if time.time() < expires_at:
                    return str(cached.get("token"))

            data = {
                "grant_type": "refresh_token",
                "client_id": self.access_secret_version(SECRET_NAMES["CLIENT_ID"]),
                "client_secret": self.access_secret_version(SECRET_NAMES["CLIENT_SECRET"]),
                "refresh_token": self.access_secret_version(SECRET_NAMES["REFRESH_TOKEN"].format(location=self.location))
            }
            headers = {"Content-Type": "application/x-www-form-urlencoded"}
            
            logger.info(f"Requesting new access token for {self.location} region")
            response = requests.post(
                AmazonConfig.AMAZON_TOKEN_URL.format(domain = ".co.uk" if self.location == "eu" else ".co.jp" if self.location == "fe" else ".com"),
                data=data,
                headers=headers,
                timeout=180
            )
            response.raise_for_status()

            token_data = response.json()

            if "access_token" not in token_data:
                raise ValueError("No access token in response")
            
            logger.info("Successfully obtained new access token")

            access_token = token_data["access_token"]
            expires_in = float(token_data.get("expires_in", 3600))
            # Refresh a bit early to avoid edge expiration.
            self._token_cache[self.location] = {
                "token": access_token,
                "expires_at": time.time() + max(expires_in - 60, 0),
            }

            return access_token

        except RequestException as e:
            logger.error(f"Failed to get access token for {self.location} region: {str(e)}")
            raise
        except ValueError as e:
            logger.error(f"Invalid response format for {self.location} region: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error getting access token for {self.location} region: {str(e)}")
            raise
    
    def refresh_access_token(self) -> None:
        """
        Refresh the access token and update self.access_token and Authorization header.
        This method is called when access errors are detected.
        """
        logger.info(f"Refreshing access token for {self.location} region due to access error")
        self._token_cache.pop(self.location, None)
        self.access_token = self.get_amazon_token()
        self.headers["Authorization"] = f"Bearer {self.access_token}"
        logger.info("Access token refreshed successfully")
    
    def _is_access_error(self, exception: Exception) -> bool:
        """Check if an exception indicates an access error (token expired or no access).

        Args:
            exception: The exception to check
        
        Returns:
            bool: True if the exception indicates an access error
        """
        if isinstance(exception, requests.exceptions.HTTPError):
            if hasattr(exception, "response") and exception.response is not None:
                status_code = exception.response.status_code
                # 4à1 unauthorized typically means expired/invalid token
                # 403 Forbiden can mean no access to resource
                if status_code in (401, 403):
                    return True
                
                # Check response body for access-related error messages
                try:
                    error_data = exception.response.json()
                    error_message = str(error_data).lower()
                    access_keyword = ["access", "unauthorized", "forbiden", "token", "account", "report"]
                    if any(keyword in error_message for keyword in access_keyword):
                        return True
                except:
                    # If we can't parse JSON, check status code
                    pass
            
            # Check exception message for access-related keywords
            error_message = str(exception).lower()
            access_keywords = ['access', 'unauthorized', 'forbidden', 'token', 'account', 'report']
            if any(keyword in error_message for keyword in access_keywords):
                return True
        
            return False


class GoogleCreds(SecretManager):
    """
    A class to handle Google API credentials and service creation.
    
    This class manages the creation of Google API credentials and services using
    service account authentication. It supports multiple API scopes and handles
    credential caching.
    
    Attributes:
        api_name (str): The name of the Google API to use (e.g., 'sheets', 'drive')
        api_version (str): The version of the API to use (e.g., 'v4')
        scopes (list[str]): List of OAuth 2.0 scopes required for the API
        _credentials (Optional[service_account.Credentials]): Cached credentials instance
    """
    
    def __init__(self, api_name: str, api_version: str, scopes: Optional[list[str]] = SCOPES) -> None:
        """
        Initialize GoogleCreds with API details and scopes.

        Args:
            api_name: The name of the Google API to use
            api_version: The version of the API to use
            scopes: List of OAuth 2.0 scopes required for the API

        Raises:
            ValueError: If api_name or api_version is empty
        """
        if not api_name or not api_version:
            raise ValueError("api_name and api_version must not be empty")
        
        super().__init__()
        self.api_name: str = api_name
        self.api_version: str = api_version
        self.scopes: list[str] = [] if not scopes else scopes
        self._credentials: Optional[service_account.Credentials] = None

    def create_credentials(self) -> service_account.Credentials:
        """
        Create or retrieve cached Google API credentials.

        Returns:
            service_account.Credentials: The credentials object

        Raises:
            ValueError: If service account info is invalid
            google_exceptions.NotFound: If service account secret is not found
            google_exceptions.PermissionDenied: If access to secret is denied
        """
        if self._credentials is not None:
            return self._credentials

        try:
            service_account_info = eval(self.access_secret_version(SECRET_NAMES["SERVICE_ACCOUNT"]))

            if not isinstance(service_account_info, dict):
                raise ValueError("Service account info must be a dictionary")
                
            self._credentials = service_account.Credentials.from_service_account_info(service_account_info, scopes=self.scopes)

            logger.info(f"Successfully created credentials for {self.api_name} API")

            return self._credentials
            
        except (SyntaxError, ValueError) as e:
            logger.error(f"Invalid service account info format: {str(e)}")
            raise ValueError(f"Invalid service account info format: {str(e)}")
        except Exception as e:
            logger.error(f"Failed to create credentials: {str(e)}")
            raise
    
    def create_service(self):
        """
        Create a Google API service instance.

        Returns:
            The Google API service instance

        Raises:
            Exception: If service creation fails
        """
        try:
            service = build(self.api_name, self.api_version, credentials=self.create_credentials(), cache_discovery=False)
            logger.info(f"Successfully created {self.api_name} service")
            return service
        except Exception as e:
            logger.error(f"Failed to create {self.api_name} service: {str(e)}")
            raise

    def clear_credentials(self) -> None:
        """
        Clear cached credentials.
        Useful for forcing credential refresh or cleanup.
        """
        self._credentials = None
        logger.debug("Cleared cached credentials")


if __name__ == "__main__":
    amazon_config = AmazonConfig("eu")