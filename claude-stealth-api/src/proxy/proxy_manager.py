"""
Intelligent Proxy Manager with Rotation and Health Checking
"""

import asyncio
import aiohttp
import random
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum


class ProxyType(Enum):
    DATACENTER = "datacenter"
    RESIDENTIAL = "residential"
    MOBILE = "mobile"


@dataclass
class ProxyNode:
    """Represents a single proxy node with health metrics"""
    host: str
    port: int
    username: Optional[str] = None
    password: Optional[str] = None
    country: str = "US"
    provider: ProxyType = ProxyType.DATACENTER
    last_used: Optional[datetime] = None
    success_rate: float = 1.0
    response_time: float = 0.0
    is_healthy: bool = True
    total_requests: int = 0
    failed_requests: int = 0

    @property
    def proxy_url(self) -> str:
        """Get formatted proxy URL"""
        if self.username and self.password:
            return f"http://{self.username}:{self.password}@{self.host}:{self.port}"
        return f"http://{self.host}:{self.port}"

    @property
    def performance_score(self) -> float:
        """Calculate overall performance score"""
        recency_score = 1.0
        if self.last_used:
            hours_since_use = (datetime.now() - self.last_used).total_seconds() / 3600
            recency_score = min(hours_since_use / 24, 1.0)

        response_score = max(0, (5.0 - self.response_time) / 5.0)

        return (self.success_rate * 0.5) + (recency_score * 0.3) + (response_score * 0.2)


class IntelligentProxyManager:
    """Manages proxy pool with intelligent selection and health monitoring"""

    def __init__(self):
        self.proxy_pool: List[ProxyNode] = []
        self.blacklisted_proxies: set = set()
        self.target_specific_pools: Dict[str, List[ProxyNode]] = {}
        self.health_check_interval = 300  # 5 minutes
        self._health_check_task = None

    async def initialize_proxy_pool(self, proxies_config: List[Dict]):
        """Initialize proxy pool from configuration"""
        for config in proxies_config:
            proxy = ProxyNode(
                host=config['host'],
                port=config['port'],
                username=config.get('username'),
                password=config.get('password'),
                country=config.get('country', 'US'),
                provider=ProxyType(config.get('provider', 'datacenter'))
            )
            self.proxy_pool.append(proxy)

        # Start health check background task
        self._health_check_task = asyncio.create_task(self._continuous_health_check())

        # Initial health check
        await self.health_check_all_proxies()

    async def add_proxy(self, proxy: ProxyNode):
        """Add a new proxy to the pool"""
        # Health check before adding
        is_healthy = await self.health_check_proxy(proxy)
        if is_healthy:
            self.proxy_pool.append(proxy)
            return True
        return False

    async def get_optimal_proxy(self,
                               target_domain: Optional[str] = None,
                               requirements: Optional[Dict] = None) -> Optional[ProxyNode]:
        """Select optimal proxy based on performance and requirements"""

        available_proxies = [p for p in self.proxy_pool if p.is_healthy]

        if not available_proxies:
            await self.emergency_proxy_refresh()
            available_proxies = [p for p in self.proxy_pool if p.is_healthy]

        if not available_proxies:
            return None

        # Apply filters based on requirements
        if requirements:
            if 'country' in requirements:
                available_proxies = [p for p in available_proxies
                                   if p.country == requirements['country']]

            if 'provider' in requirements:
                provider_type = ProxyType(requirements['provider'])
                available_proxies = [p for p in available_proxies
                                   if p.provider == provider_type]

        if not available_proxies:
            return None

        # Select by performance score
        optimal_proxy = self._select_by_performance_score(available_proxies, target_domain)

        # Mark as used
        optimal_proxy.last_used = datetime.now()

        return optimal_proxy

    def _select_by_performance_score(self,
                                    proxies: List[ProxyNode],
                                    target: Optional[str] = None) -> ProxyNode:
        """Select proxy based on calculated performance score"""

        scores = []
        for proxy in proxies:
            score = proxy.performance_score

            # Bonus for target-specific experience
            if target and target in self.target_specific_pools:
                if proxy in self.target_specific_pools[target]:
                    score += 0.1

            scores.append((score, proxy))

        # Select from top performers with weighted randomization
        scores.sort(reverse=True)
        top_proxies = scores[:min(5, len(scores))]

        weights = [score for score, _ in top_proxies]
        selected = random.choices([proxy for _, proxy in top_proxies], weights=weights)[0]

        return selected

    async def health_check_proxy(self, proxy: ProxyNode) -> bool:
        """Perform health check on a single proxy"""
        try:
            start_time = asyncio.get_event_loop().time()

            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "http://httpbin.org/ip",
                    proxy=proxy.proxy_url,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:

                    end_time = asyncio.get_event_loop().time()
                    proxy.response_time = end_time - start_time

                    if response.status == 200:
                        proxy.is_healthy = True
                        proxy.success_rate = min(proxy.success_rate + 0.1, 1.0)
                        return True

        except Exception as e:
            proxy.is_healthy = False
            proxy.success_rate = max(proxy.success_rate - 0.2, 0.0)
            proxy.failed_requests += 1

        return False

    async def health_check_all_proxies(self):
        """Health check all proxies in the pool"""
        tasks = [self.health_check_proxy(proxy) for proxy in self.proxy_pool]
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _continuous_health_check(self):
        """Background task for continuous health monitoring"""
        while True:
            try:
                await asyncio.sleep(self.health_check_interval)
                await self.health_check_all_proxies()
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Error in continuous health check: {e}")

    async def emergency_proxy_refresh(self):
        """Emergency procedure to refresh proxy pool"""
        print("⚠️ Emergency proxy refresh initiated")

        # Re-check all proxies
        await self.health_check_all_proxies()

        # Remove consistently failing proxies
        self.proxy_pool = [p for p in self.proxy_pool
                          if p.success_rate > 0.1 or p.total_requests < 10]

        print(f"✅ Proxy pool refreshed: {len([p for p in self.proxy_pool if p.is_healthy])} healthy proxies")

    def update_proxy_stats(self, proxy: ProxyNode, success: bool, response_time: float):
        """Update proxy statistics after a request"""
        proxy.total_requests += 1
        proxy.last_used = datetime.now()
        proxy.response_time = response_time

        if success:
            proxy.success_rate = (proxy.success_rate * 0.9) + 0.1
        else:
            proxy.failed_requests += 1
            proxy.success_rate = proxy.success_rate * 0.9

        # Mark as unhealthy if success rate drops too low
        if proxy.success_rate < 0.3:
            proxy.is_healthy = False

    def get_pool_statistics(self) -> Dict:
        """Get statistics about the proxy pool"""
        healthy_proxies = [p for p in self.proxy_pool if p.is_healthy]

        stats = {
            'total_proxies': len(self.proxy_pool),
            'healthy_proxies': len(healthy_proxies),
            'average_success_rate': sum(p.success_rate for p in healthy_proxies) / max(len(healthy_proxies), 1),
            'average_response_time': sum(p.response_time for p in healthy_proxies) / max(len(healthy_proxies), 1),
            'by_country': {},
            'by_provider': {}
        }

        # Group by country
        for proxy in healthy_proxies:
            stats['by_country'][proxy.country] = stats['by_country'].get(proxy.country, 0) + 1
            stats['by_provider'][proxy.provider.value] = stats['by_provider'].get(proxy.provider.value, 0) + 1

        return stats

    def stop(self):
        """Stop background tasks"""
        if self._health_check_task:
            self._health_check_task.cancel()
