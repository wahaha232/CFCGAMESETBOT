# Privacy Policy — CFCGAMESETBOT

**Effective Date:** December 17, 2026  
**Application Name:** CFCGAMESETBOT  
**Contact Email:** wahaha232@gmail.com  
**Project Homepage:** https://github.com/wahaha232/CFCGAMESETBOT

## 1. Overview
CFCGAMESETBOT is a self-hosted, local Windows desktop automation tool operated solely by its owner to generate and upload automated Chelsea FC sports news videos and custom thumbnails to the owner's own YouTube channel via the YouTube Data API v3.

## 2. Google / YouTube API Data Usage
- **Scope Requested:** `https://www.googleapis.com/auth/youtube.upload`
- **Purpose:** Strictly limited to uploading locally rendered MP4 videos and custom JPEG/PNG thumbnails to the authenticated owner's YouTube channel.
- **No Third-Party Data Collection:** CFCGAMESETBOT does not collect, store, process, sell, or share any personal data from external users or third parties.

## 3. Data Storage & Security
- OAuth 2.0 credentials (`client_secrets.json`) and access/refresh tokens (`youtube_token.json`) are stored **exclusively on the owner's local machine** and are excluded from version control (`.gitignore`).
- No credentials, tokens, or user data are transmitted to any third-party servers other than Google's official OAuth 2.0 and YouTube Data API v3 endpoints.

## 4. Revoking Access
The user may revoke CFCGAMESETBOT's access to their Google account at any time via [Google Account Permissions](https://myaccount.google.com/permissions) and delete the local `youtube_token.json` file.

## 5. Google API Services User Data Policy
CFCGAMESETBOT's use and transfer to any other app of information received from Google APIs adheres to the [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy), including the Limited Use requirements.
