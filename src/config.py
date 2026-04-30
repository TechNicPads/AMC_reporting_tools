import logging
import os
import requests
import threading
import time
import json
import datetime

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

_USER_ADC_WARNING_EMITTED = False


def _credentials_from_application_default_json() -> Optional[service_account.Credentials]:
    """If GOOGLE_APPLICATION_CREDENTIALS points to a service account key file, load it."""
    path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not path or not os.path.isfile(path):
        return None
    return service_account.Credentials.from_service_account_file(
        path,
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )


def _warn_user_adc_if_no_key_file() -> None:
    global _USER_ADC_WARNING_EMITTED
    if _USER_ADC_WARNING_EMITTED:
        return
    if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        return
    _USER_ADC_WARNING_EMITTED = True
    logger.warning(
        "GOOGLE_APPLICATION_CREDENTIALS is not set. Google clients (Secret Manager, etc.) "
        "fall back to user Application Default Credentials. That path uses oauth2.googleapis.com "
        "refresh_token and often fails with SSLEOFError on Windows (especially Python 3.14). "
        "Fix: download a JSON key for your service account (e.g. report-tools@patrickscriptproject.iam.gserviceaccount.com), "
        "then in PowerShell before running the script: "
        "$env:GOOGLE_APPLICATION_CREDENTIALS='C:\\\\path\\\\to\\\\report-tools-key.json'"
    )


# Constants
SECRET_NAMES: Dict[str, str] = {
    "CLIENT_ID": "amazon_client_id",
    "CLIENT_SECRET": "amazon_client_secret",
    "REFRESH_TOKEN": "amazon_refresh_token_{location}",
    "SERVICE_ACCOUNT": "tech_service_account",
    "GOOGLE_CLIENT_ID": "google_client_id",
    "GOOGLE_CLIENT_SECRET": "google_client_secret"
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
            creds = _credentials_from_application_default_json()
            if creds is not None:
                client = secretmanager.SecretManagerServiceClient(credentials=creds)
            else:
                _warn_user_adc_if_no_key_file()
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
    _token_refresh_locks: Dict[str, threading.Lock] = {}
    _token_refresh_locks_mutex = threading.Lock()

    @classmethod
    def _token_refresh_lock(cls, location: str) -> threading.Lock:
        with cls._token_refresh_locks_mutex:
            if location not in cls._token_refresh_locks:
                cls._token_refresh_locks[location] = threading.Lock()
            return cls._token_refresh_locks[location]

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

            with self._token_refresh_lock(self.location):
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
    
    def __init__(self, api_name: str, api_version: str, scopes: Optional[list[str]] = None, use_secret_file: bool = False) -> None:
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
            
        self.api_name: str = api_name
        self.api_version: str = api_version
        self.scopes: list[str] = [] if not scopes else scopes

        if use_secret_file:
            self.secret_file = json.loads(self.access_secret_version(SECRET_NAMES["SECRET_FILE"]))
        else:
            self.secret_file = None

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
            if self.secret_file:
            # Use secret file for credentials
                self._credentials = Credentials(
                    self.secret_file["access_token"],
                    refresh_token=self.secret_file["refresh_token"],
                    client_id=self.access_secret_version(SECRET_NAMES["GOOGLE_CLIENT_ID"]),
                    client_secret=self.access_secret_version(SECRET_NAMES["GOOGLE_CLIENT_SECRET"]),
                    token_uri="https://oauth2.googleapis.com/token",
                    expiry=datetime.datetime.fromtimestamp(self.secret_file["expiresAt"])
                )

                if self._credentials.expired:
                    print("Tokens expired.")
                    print("Refresh in progress...")

                    self._credentials.refresh(Request())

                    print("Tokens refreshed.")
                    print(f"New credentials expire on {self._credentials.expiry}")
            else:
                service_account_info = json.loads(self.access_secret_version(SECRET_NAMES["SERVICE_ACCOUNT"]))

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


_bigquery_sa_cache: Optional[service_account.Credentials] = None
_bigquery_sa_lock = threading.Lock()


def get_bigquery_service_account_credentials() -> service_account.Credentials:
    """
    Credentials for BigQuery.

    1) If ``GOOGLE_APPLICATION_CREDENTIALS`` is set to a service account JSON key file, use it
       (recommended on Windows / Python 3.14 to avoid user OAuth refresh to oauth2.googleapis.com).
    2) Else load the same JSON as Sheets from Secret Manager ``tech_service_account`` (requires
       Secret Manager access via ADC or step 1 for the first call).
    """
    global _bigquery_sa_cache
    with _bigquery_sa_lock:
        if _bigquery_sa_cache is None:
            file_creds = _credentials_from_application_default_json()
            if file_creds is not None:
                _bigquery_sa_cache = file_creds
                logger.info(
                    "BigQuery credentials loaded from GOOGLE_APPLICATION_CREDENTIALS (%s)",
                    os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"),
                )
            else:
                _warn_user_adc_if_no_key_file()
                helper = GoogleCreds(
                    "sheets",
                    "v4",
                    scopes=["https://www.googleapis.com/auth/cloud-platform"],
                )
                _bigquery_sa_cache = helper.create_credentials()
                logger.info("BigQuery credentials loaded from Secret Manager (tech_service_account)")
        return _bigquery_sa_cache


if __name__ == "__main__":
    amazon_config = AmazonConfig("eu")