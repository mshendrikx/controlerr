#!/usr/bin/env python3

import os
import sys
import requests
from dotenv import load_dotenv
from typing import Dict, List, Optional
from datetime import datetime, timedelta

class JellyseerrAPI:
    def __init__(self):
        load_dotenv()
        
        # Jellyseerr configuration
        self.base_url = os.getenv('JELLYSEERR_URL')
        self.api_key = os.getenv('JELLYSEERR_API_KEY')
        self.days_threshold = int(os.getenv('DAYS_THRESHOLD', '30'))
        
        # Sonarr configuration
        self.sonarr_url = os.getenv('SONARR_URL')
        self.sonarr_api_key = os.getenv('SONARR_API_KEY')
        
        # Radarr configuration
        self.radarr_url = os.getenv('RADARR_URL')
        self.radarr_api_key = os.getenv('RADARR_API_KEY')
        
        if not self.base_url or not self.api_key:
            print("Error: Please configure JELLYSEERR_URL and JELLYSEERR_API_KEY in .env file")
            sys.exit(1)
            
        self.headers = {
            'X-Api-Key': self.api_key,
            'Accept': 'application/json'
        }
        
        self.sonarr_headers = {
            'X-Api-Key': self.sonarr_api_key,
            'Accept': 'application/json'
        } if self.sonarr_api_key else None
        
        self.radarr_headers = {
            'X-Api-Key': self.radarr_api_key,
            'Accept': 'application/json'
        } if self.radarr_api_key else None

    def get_requests(self, filter_status: Optional[str] = None) -> Dict:
        """
        Get all media requests from Jellyseerr
        
        Args:
            filter_status: Filter by status (pending, approved, declined)
            
        Returns:
            Dictionary containing all request data
        """
        endpoint = f"{self.base_url}/api/v1/request"
        
        # First get the total count of requests
        params = {
            'take': 1,
            'skip': 0,
            'sort': 'added'
        }
        
        if filter_status:
            params['filter'] = filter_status
            
        try:
            # Get total count first
            response = requests.get(endpoint, headers=self.headers, params=params)
            response.raise_for_status()
            total_count = response.json().get('pageInfo', {}).get('results', 0)
            
            if total_count == 0:
                return {'pageInfo': {'results': 0}, 'results': []}
            
            # Now get all requests in one call
            params['take'] = total_count
            params['skip'] = 0
            
            response = requests.get(endpoint, headers=self.headers, params=params)
            response.raise_for_status()
            return response.json()
            
        except requests.RequestException as e:
            print(f"Error fetching requests: {str(e)}")
            return None

    def delete_from_sonarr(self, series_id: int, delete_files: bool = True) -> bool:
        """Delete a series from Sonarr"""
        if not self.sonarr_headers:
            return False
            
        try:
            endpoint = f"{self.sonarr_url}/api/v3/series/{series_id}"
            params = {'deleteFiles': 'true' if delete_files else 'false'}
            response = requests.delete(endpoint, headers=self.sonarr_headers, params=params)
            response.raise_for_status()
            return True
        except requests.RequestException as e:
            print(f"Error deleting from Sonarr: {str(e)}")
            return False
            
    def delete_from_radarr(self, movie_id: int, delete_files: bool = True) -> bool:
        """Delete a movie from Radarr"""
        if not self.radarr_headers:
            return False
            
        try:
            endpoint = f"{self.radarr_url}/api/v3/movie/{movie_id}"
            params = {'deleteFiles': 'true' if delete_files else 'false'}
            response = requests.delete(endpoint, headers=self.radarr_headers, params=params)
            response.raise_for_status()
            return True
        except requests.RequestException as e:
            print(f"Error deleting from Radarr: {str(e)}")
            return False
            
    def delete_jellyseerr_request(self, request_id: int) -> bool:
        """Delete a request from Jellyseerr"""
        try:
            endpoint = f"{self.base_url}/api/v1/request/{request_id}"
            response = requests.delete(endpoint, headers=self.headers)
            response.raise_for_status()
            return True
        except requests.RequestException as e:
            print(f"Error deleting Jellyseerr request: {str(e)}")
            return False

    def is_within_threshold(self, media_added_at: str) -> bool:
        """
        Check if the media was added within the threshold period
        
        Args:
            media_added_at: ISO format date string when media was added
            
        Returns:
            bool: True if within threshold, False otherwise
        """
        if not media_added_at:
            return False
            
        try:
            added_date = datetime.fromisoformat(media_added_at.replace('Z', '+00:00'))
            threshold_date = datetime.now(added_date.tzinfo) - timedelta(days=self.days_threshold)
            return added_date > threshold_date
        except (ValueError, TypeError):
            return False
            
    def handle_media_deletion(self, request: Dict) -> bool:
        """Handle the deletion of media from appropriate service"""
        media = request.get('media', {})
        media_type = media.get('mediaType')
        external_id = media.get('externalServiceId')
        request_id = request.get('id')
        
        if not external_id or not request_id:
            return False
            
        success = False
        if media_type == 'tv':
            success = self.delete_from_sonarr(external_id)
        elif media_type == 'movie':
            success = self.delete_from_radarr(external_id)
            
        if success:
            return self.delete_jellyseerr_request(request_id)
        return False

    def process_requests(self, requests_data: Dict):
        """Process and optionally delete requests"""
        if not requests_data:
            print("No requests found or error occurred")
            return
            
        for request in requests_data.get('results', []):
            status = request.get('status')
            media = request.get('media', {})
            requested_by = request.get('requestedBy', {})
            media_added_at = media.get('mediaAddedAt')
            
            if not self.is_within_threshold(media_added_at):
                continue
            
            print("\n" + "="*50)
            print(f"Request ID: {request.get('id')}")
            print(f"Title: {media.get('title')}")
            print(f"Type: {media.get('mediaType')}")
            print(f"Status: {status}")
            print(f"Requested by: {requested_by.get('displayName')}")
            print(f"Created: {request.get('createdAt')}")
            print(f"Media Added: {media_added_at}")
            
            # Delete media if within threshold
            if self.is_within_threshold(media_added_at):
                if self.handle_media_deletion(request):
                    print("✓ Successfully deleted media and request")
                else:
                    print("⨯ Failed to delete media and/or request")
            
            print("="*50)

def main():
    jellyseerr = JellyseerrAPI()
    
    # Get all requests
    requests_data = jellyseerr.get_requests()
    
    if requests_data:
        total_requests = requests_data.get('pageInfo', {}).get('results', 0)
        print(f"\nFetched all requests: {total_requests} total")
        jellyseerr.process_requests(requests_data)
    
if __name__ == "__main__":
    main()