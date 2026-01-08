// k6-stampede.js: hot-id hammer for singleflight coalescing
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Counter } from 'k6/metrics';

const API_BASE = __ENV.API_BASE || 'http://localhost:8085';

// Custom metrics
const dbHits = new Counter('db_hits');
const cacheHits = new Counter('cache_hits');
const singleflightGroups = new Counter('singleflight_groups');

export const options = {
  scenarios: {
    stampede: {
      executor: 'constant-vus',
      vus: 50,              // 50 concurrent users
      duration: '30s',      // For 30 seconds
    },
  },
  thresholds: {
    http_req_duration: ['p(95)<200'],  // Faster response due to caching
    checks: ['rate>0.99'],             // Very high success rate
    'http_reqs{expected_response:true}': ['rate>0.99'],
  },
};

// Single paste ID that all VUs will hammer
let hotPasteId = null;

export function setup() {
  // Create one paste that everyone will read
  console.log('Creating hot paste for stampede test...');
  
  const payload = {
    content: 'This is the hot paste that everyone will read simultaneously!',
    ttl_sec: 3600,
    title: 'Hot Paste',
    syntax: 'plain'
  };
  
  const response = http.post(`${API_BASE}/v1/pastes`, JSON.stringify(payload), {
    headers: { 'Content-Type': 'application/json' },
  });
  
  if (response.status === 201) {
    const body = JSON.parse(response.body);
    console.log(`Created hot paste: ${body.id}`);
    return { hotPasteId: body.id };
  } else {
    throw new Error('Failed to create hot paste');
  }
}

export default function(data) {
  const { hotPasteId } = data;
  
  if (!hotPasteId) {
    throw new Error('No hot paste ID available');
  }
  
  // Everyone reads the same paste simultaneously
  const response = http.get(`${API_BASE}/v1/pastes/${hotPasteId}`);
  
  const success = check(response, {
    'status is 200': (r) => r.status === 200,
    'has correct content': (r) => {
      if (r.status !== 200) return false;
      const body = JSON.parse(r.body);
      return body.content.includes('hot paste');
    },
    'response time under 200ms': (r) => r.timings.duration < 200,
  });
  
  // Track cache behavior
  const cacheHeader = response.headers['X-Cache'];
  if (cacheHeader === 'hit') {
    cacheHits.add(1);
  } else if (cacheHeader === 'miss') {
    // This should be rare due to singleflight
    dbHits.add(1);
  }
  
  // No sleep - maximum concurrency to test stampede protection
}

export function handleSummary(data) {
  const dbHitCount = data.metrics.db_hits?.values?.count || 0;
  const cacheHitCount = data.metrics.cache_hits?.values?.count || 0;
  const totalRequests = data.metrics.http_reqs?.values?.count || 0;
  
  console.log(`\n=== Stampede Test Results ===`);
  console.log(`Total requests: ${totalRequests}`);
  console.log(`DB hits (cache misses): ${dbHitCount}`);
  console.log(`Cache hits: ${cacheHitCount}`);
  
  if (totalRequests > 0) {
    const dbHitRate = (dbHitCount / totalRequests * 100).toFixed(2);
    const cacheHitRate = (cacheHitCount / totalRequests * 100).toFixed(2);
    
    console.log(`DB hit rate: ${dbHitRate}%`);
    console.log(`Cache hit rate: ${cacheHitRate}%`);
    
    // With singleflight, we should see very few DB hits
    if (dbHitCount <= 5) {
      console.log('✅ Singleflight working correctly - low DB hit count');
    } else {
      console.log('❌ Possible singleflight issue - high DB hit count');
    }
  }
  
  return {
    'stdout': JSON.stringify(data, null, 2),
  };
}
