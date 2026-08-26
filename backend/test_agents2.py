import asyncio
from app.agents.debug_agent import DebugAgent
from app.agents.review_agent import CodeReviewAgent
from app.agents.test_agent import TestAgent

async def test():
    # Test DebugAgent
    debug = DebugAgent(r'C:\Users\Chandana\devmind-ai')
    result = debug.analyze_error('TypeError: Cannot read property of undefined', 'file "backend/app/main.py", line 10')
    print('Debug:', result.problem, result.confidence)
    
    # Test ReviewAgent
    review = CodeReviewAgent(r'C:\Users\Chandana\devmind-ai')
    report = review.review_project()
    print('Review: Total issues:', report['total_issues'])
    
    # Test TestAgent
    test_agent = TestAgent(r'C:\Users\Chandana\devmind-ai')
    tests = test_agent.generate_tests('backend/app/main.py')
    print('Test: Generated', len(tests), 'test files')

asyncio.run(test())