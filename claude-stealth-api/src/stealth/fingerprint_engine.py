"""
Advanced Stealth Fingerprint Engine
Mimics real browser behavior with dynamic headers and TLS fingerprinting
"""

import random
import time
from typing import Dict, List, Optional
from dataclasses import dataclass
from enum import Enum


class BrowserType(Enum):
    CHROME = "chrome"
    FIREFOX = "firefox"
    SAFARI = "safari"
    MOBILE_CHROME = "mobile_chrome"
    MOBILE_SAFARI = "mobile_safari"


class StealthLevel(Enum):
    PASSIVE = "passive"
    ACTIVE = "active"
    AGGRESSIVE = "aggressive"
    GHOST = "ghost"


@dataclass
class BrowserProfile:
    user_agent: str
    accept: str
    accept_language: str
    accept_encoding: str
    dnt: str
    browser_type: BrowserType
    platform: str
    sec_fetch_dest: str = "document"
    sec_fetch_mode: str = "navigate"
    sec_fetch_site: str = "cross-site"


class StealthFingerprintEngine:
    """Advanced fingerprinting engine that mimics real browser behavior"""

    def __init__(self):
        self.user_agent_pool = self._initialize_user_agent_pool()
        self.tls_configs = self._initialize_tls_configs()

    def _initialize_user_agent_pool(self) -> Dict[BrowserType, List[str]]:
        """Initialize pool of realistic user agents"""
        return {
            BrowserType.CHROME: [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            ],
            BrowserType.FIREFOX: [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0',
                'Mozilla/5.0 (X11; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0',
            ],
            BrowserType.SAFARI: [
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
            ],
            BrowserType.MOBILE_CHROME: [
                'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
                'Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
            ],
            BrowserType.MOBILE_SAFARI: [
                'Mozilla/5.0 (iPhone; CPU iPhone OS 17_1_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Mobile/15E148 Safari/604.1',
            ]
        }

    def _initialize_tls_configs(self) -> Dict[BrowserType, Dict]:
        """Initialize TLS fingerprinting configurations"""
        return {
            BrowserType.CHROME: {
                'ciphers': 'TLS_AES_128_GCM_SHA256:TLS_AES_256_GCM_SHA384:TLS_CHACHA20_POLY1305_SHA256',
                'curves': 'X25519:P-256:P-384',
                'signature_algorithms': 'ecdsa_secp256r1_sha256:rsa_pss_rsae_sha256:rsa_pkcs1_sha256'
            },
            BrowserType.FIREFOX: {
                'ciphers': 'TLS_AES_128_GCM_SHA256:TLS_CHACHA20_POLY1305_SHA256:TLS_AES_256_GCM_SHA384',
                'curves': 'X25519:P-256:P-384:P-521',
                'signature_algorithms': 'ecdsa_secp256r1_sha256:ecdsa_secp384r1_sha384:rsa_pss_rsae_sha256'
            }
        }

    def generate_browser_profile(self,
                                 browser_type: Optional[BrowserType] = None,
                                 stealth_level: StealthLevel = StealthLevel.AGGRESSIVE) -> BrowserProfile:
        """Generate a complete browser profile for stealth requests"""

        if not browser_type:
            browser_type = random.choice(list(BrowserType))

        user_agent = random.choice(self.user_agent_pool[browser_type])

        # Generate appropriate headers based on browser type
        if browser_type in [BrowserType.CHROME, BrowserType.MOBILE_CHROME]:
            profile = BrowserProfile(
                user_agent=user_agent,
                accept='text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
                accept_language='en-US,en;q=0.9',
                accept_encoding='gzip, deflate, br',
                dnt='1',
                browser_type=browser_type,
                platform='Win32' if 'Windows' in user_agent else 'MacIntel' if 'Mac' in user_agent else 'Linux x86_64'
            )
        elif browser_type == BrowserType.FIREFOX:
            profile = BrowserProfile(
                user_agent=user_agent,
                accept='text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                accept_language='en-US,en;q=0.5',
                accept_encoding='gzip, deflate, br',
                dnt='1',
                browser_type=browser_type,
                platform='Win32' if 'Windows' in user_agent else 'MacIntel' if 'Mac' in user_agent else 'Linux x86_64'
            )
        else:  # Safari
            profile = BrowserProfile(
                user_agent=user_agent,
                accept='text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                accept_language='en-US,en;q=0.9',
                accept_encoding='gzip, deflate, br',
                dnt='1',
                browser_type=browser_type,
                platform='MacIntel'
            )

        return profile

    def generate_stealth_headers(self,
                                profile: BrowserProfile,
                                referer: Optional[str] = None,
                                custom_headers: Optional[Dict] = None) -> Dict[str, str]:
        """Generate complete set of stealth headers"""

        headers = {
            'User-Agent': profile.user_agent,
            'Accept': profile.accept,
            'Accept-Language': profile.accept_language,
            'Accept-Encoding': profile.accept_encoding,
            'DNT': profile.dnt,
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': profile.sec_fetch_dest,
            'Sec-Fetch-Mode': profile.sec_fetch_mode,
            'Sec-Fetch-Site': profile.sec_fetch_site,
            'Sec-Fetch-User': '?1',
            'Cache-Control': 'max-age=0',
        }

        if referer:
            headers['Referer'] = referer

        # Add custom headers if provided
        if custom_headers:
            headers.update(custom_headers)

        # Reorder headers to match real browser order
        return self._reorder_headers_like_browser(headers, profile.browser_type)

    def _reorder_headers_like_browser(self, headers: Dict[str, str], browser_type: BrowserType) -> Dict[str, str]:
        """Reorder headers to match real browser behavior"""

        # Chrome-like order
        chrome_order = [
            'Host', 'Connection', 'Cache-Control', 'sec-ch-ua', 'sec-ch-ua-mobile',
            'sec-ch-ua-platform', 'Upgrade-Insecure-Requests', 'User-Agent',
            'Accept', 'Sec-Fetch-Site', 'Sec-Fetch-Mode', 'Sec-Fetch-User',
            'Sec-Fetch-Dest', 'Accept-Encoding', 'Accept-Language', 'Referer'
        ]

        # Firefox-like order
        firefox_order = [
            'Host', 'User-Agent', 'Accept', 'Accept-Language', 'Accept-Encoding',
            'Connection', 'Upgrade-Insecure-Requests', 'Sec-Fetch-Dest',
            'Sec-Fetch-Mode', 'Sec-Fetch-Site', 'Referer'
        ]

        order = chrome_order if browser_type in [BrowserType.CHROME, BrowserType.MOBILE_CHROME] else firefox_order

        ordered_headers = {}
        for key in order:
            if key in headers:
                ordered_headers[key] = headers[key]

        # Add remaining headers
        for key, value in headers.items():
            if key not in ordered_headers:
                ordered_headers[key] = value

        return ordered_headers

    def add_random_jitter(self, min_ms: int = 50, max_ms: int = 500) -> float:
        """Add random timing jitter to mimic human behavior"""
        jitter = random.uniform(min_ms, max_ms) / 1000.0
        time.sleep(jitter)
        return jitter

    def get_tls_config(self, browser_type: BrowserType) -> Dict:
        """Get TLS configuration for specific browser type"""
        return self.tls_configs.get(browser_type, self.tls_configs[BrowserType.CHROME])
