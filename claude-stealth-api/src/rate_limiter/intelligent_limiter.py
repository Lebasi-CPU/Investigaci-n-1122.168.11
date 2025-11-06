"""
Intelligent Rate Limiter with ML-based Pattern Learning
"""

import asyncio
import random
import time
import numpy as np
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from collections import defaultdict, deque


class IntelligentRateLimiter:
    """ML-powered rate limiter that learns target patterns"""

    def __init__(self):
        self.request_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
        self.target_patterns: Dict[str, Dict] = {}
        self.response_history: Dict[str, List[Dict]] = defaultdict(list)
        self.rate_limit_events: Dict[str, List[datetime]] = defaultdict(list)

    def record_request(self, target: str, timestamp: Optional[float] = None):
        """Record a request for rate limiting analysis"""
        if timestamp is None:
            timestamp = time.time()

        self.request_history[target].append(timestamp)

    def record_response(self, target: str, status_code: int, response_time: float, headers: Dict):
        """Record response data for pattern learning"""
        response_data = {
            'timestamp': time.time(),
            'status_code': status_code,
            'response_time': response_time,
            'headers': headers
        }

        self.response_history[target].append(response_data)

        # Keep only last 200 responses per target
        if len(self.response_history[target]) > 200:
            self.response_history[target] = self.response_history[target][-200:]

        # Analyze for rate limiting
        self._analyze_response_for_rate_limiting(target, response_data)

    def _analyze_response_for_rate_limiting(self, target: str, response_data: Dict):
        """Analyze response for rate limiting signals"""

        status_code = response_data['status_code']
        headers = response_data['headers']

        # Detect rate limiting
        is_rate_limited = False

        if status_code == 429:  # Too Many Requests
            is_rate_limited = True
        elif status_code in [403, 503]:
            # Check if it's rate limiting or other issue
            if 'retry-after' in headers or 'x-ratelimit' in str(headers).lower():
                is_rate_limited = True

        if is_rate_limited:
            self.rate_limit_events[target].append(datetime.now())

            # Update target pattern
            if target not in self.target_patterns:
                self.target_patterns[target] = {}

            self.target_patterns[target]['detected_rate_limit'] = True
            self.target_patterns[target]['last_rate_limit'] = datetime.now()

            # Extract rate limit info from headers
            if 'x-ratelimit-limit' in headers:
                self.target_patterns[target]['requests_per_window'] = int(headers['x-ratelimit-limit'])

            if 'x-ratelimit-window' in headers:
                self.target_patterns[target]['window_seconds'] = int(headers['x-ratelimit-window'])

            if 'retry-after' in headers:
                self.target_patterns[target]['retry_after'] = int(headers['retry-after'])

    async def calculate_optimal_delay(self, target: str, recent_status: Optional[int] = None) -> float:
        """Calculate optimal delay before next request"""

        # Base delay
        base_delay = 1.0

        # Check if we have patterns for this target
        if target in self.target_patterns:
            pattern = self.target_patterns[target]

            if pattern.get('detected_rate_limit'):
                # Conservative approach after rate limiting
                if 'retry_after' in pattern:
                    base_delay = max(base_delay, pattern['retry_after'])
                else:
                    base_delay = 5.0  # Default conservative delay

                # Check how recent the rate limit was
                if 'last_rate_limit' in pattern:
                    time_since_limit = (datetime.now() - pattern['last_rate_limit']).total_seconds()
                    if time_since_limit < 60:  # Within last minute
                        base_delay *= 2

            # Use learned optimal delay if available
            if 'optimal_delay' in pattern:
                base_delay = max(base_delay, pattern['optimal_delay'])

        # Adjust based on recent status
        if recent_status == 429:
            base_delay *= 10
        elif recent_status in [403, 503]:
            base_delay *= 5
        elif recent_status and recent_status >= 500:
            base_delay *= 3

        # Calculate delay based on recent request frequency
        recent_requests = list(self.request_history.get(target, []))
        if len(recent_requests) >= 2:
            avg_interval = self._calculate_average_interval(recent_requests)

            # If we're going too fast, slow down
            if avg_interval < 1.0:
                base_delay = max(base_delay, 2.0)

        # Add intelligent jitter to mimic human behavior
        jitter = self._calculate_human_jitter(base_delay)
        final_delay = base_delay * jitter

        # Ensure minimum delay
        final_delay = max(final_delay, 0.5)

        return final_delay

    def _calculate_average_interval(self, timestamps: List[float]) -> float:
        """Calculate average interval between requests"""
        if len(timestamps) < 2:
            return 0.0

        intervals = [timestamps[i] - timestamps[i-1] for i in range(1, len(timestamps))]
        return np.mean(intervals) if intervals else 0.0

    def _calculate_human_jitter(self, base_delay: float) -> float:
        """Calculate jitter that mimics human behavior"""

        # Human behavior has more variance at longer delays
        variance = 0.3 + (base_delay * 0.1)
        variance = min(variance, 0.8)  # Cap variance

        # Use beta distribution for more realistic variation
        jitter = np.random.beta(2, 2)  # Centered around 0.5
        jitter = 0.5 + (jitter * variance)  # Scale to reasonable range

        return max(0.7, min(1.8, jitter))  # Clamp to reasonable bounds

    async def learn_target_patterns(self, target: str):
        """Analyze responses to learn optimal patterns for target"""

        responses = self.response_history.get(target, [])
        if len(responses) < 10:
            return  # Not enough data

        # Calculate success rate
        successful_responses = [r for r in responses if 200 <= r['status_code'] < 300]
        success_rate = len(successful_responses) / len(responses)

        # Calculate average response time
        avg_response_time = np.mean([r['response_time'] for r in responses])

        # Analyze rate limiting frequency
        rate_limit_events = self.rate_limit_events.get(target, [])
        recent_events = [e for e in rate_limit_events if e > datetime.now() - timedelta(hours=1)]

        # Calculate optimal requests per minute
        if len(recent_events) > 0:
            # We're hitting rate limits, slow down
            optimal_rpm = 10
        elif success_rate > 0.95:
            # High success rate, we can potentially go faster
            optimal_rpm = 60
        else:
            # Moderate success rate
            optimal_rpm = 30

        # Calculate optimal delay
        optimal_delay = 60.0 / optimal_rpm

        # Store learned patterns
        self.target_patterns[target] = {
            'success_rate': success_rate,
            'avg_response_time': avg_response_time,
            'optimal_delay': optimal_delay,
            'optimal_requests_per_minute': optimal_rpm,
            'last_learned': datetime.now(),
            'sample_size': len(responses)
        }

    def get_target_patterns(self, target: str) -> Optional[Dict]:
        """Get learned patterns for a target"""
        return self.target_patterns.get(target)

    async def adaptive_backoff(self, target: str, failure_count: int) -> float:
        """Calculate adaptive backoff delay based on failures"""

        # Exponential backoff with jitter
        base = 2.0
        max_delay = 300.0  # 5 minutes max

        delay = min(base ** failure_count, max_delay)

        # Add jitter
        jitter = random.uniform(0.5, 1.5)
        delay *= jitter

        return delay

    def should_allow_request(self, target: str, window_seconds: int = 60) -> Tuple[bool, Optional[float]]:
        """Check if request should be allowed based on recent activity"""

        recent_requests = [
            ts for ts in self.request_history.get(target, [])
            if time.time() - ts < window_seconds
        ]

        # Get target pattern if available
        pattern = self.target_patterns.get(target, {})
        max_requests = pattern.get('optimal_requests_per_minute', 30)

        # Scale to the window
        max_requests_in_window = (max_requests * window_seconds) / 60

        if len(recent_requests) >= max_requests_in_window:
            # Calculate time until oldest request expires
            oldest_request = min(recent_requests)
            wait_time = window_seconds - (time.time() - oldest_request)
            return False, max(0, wait_time)

        return True, None

    def get_statistics(self) -> Dict:
        """Get rate limiter statistics"""

        stats = {
            'total_targets': len(self.target_patterns),
            'total_requests': sum(len(hist) for hist in self.request_history.values()),
            'targets': {}
        }

        for target, pattern in self.target_patterns.items():
            stats['targets'][target] = {
                'requests': len(self.request_history.get(target, [])),
                'success_rate': pattern.get('success_rate', 0),
                'optimal_rpm': pattern.get('optimal_requests_per_minute', 0),
                'rate_limit_events': len(self.rate_limit_events.get(target, []))
            }

        return stats
