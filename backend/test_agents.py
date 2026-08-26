from app.agents.debug_agent import DebugAgent
from app.agents.review_agent import CodeReviewAgent
from app.agents.test_agent import TestAgent

# Test DebugAgent
print("=== DebugAgent ===")
agent = DebugAgent(r'C:\Users\Chandana\devmind-ai')
result = agent.analyze_error(
    'TypeError: Cannot read property of undefined',
    'file "backend/app/main.py", line 10'
)
print(f'File: {result.likely_file}')
print(f'Problem: {result.problem}')
print(f'Confidence: {result.confidence}')
print(f'Fix: {result.suggested_fix[:100]}...')

# Test CodeReviewAgent
print("\n=== CodeReviewAgent ===")
review = CodeReviewAgent(r'C:\Users\Chandana\devmind-ai')
result = review.review_project()
print(f'Total files: {result["total_files"]}')
print(f'Total issues: {result["total_issues"]}')
print(f'By severity: {result["by_severity"]}')
print(f'By category: {result["by_category"]}')

# Test TestAgent
print("\n=== TestAgent ===")
test = TestAgent(r'C:\Users\Chandana\devmind-ai')
tests = test.generate_tests('backend/app/main.py')
for t in tests:
    print(f'Test file: {t.name}')
    print(f'Type: {t.type}')
    print(f'Code preview: {t.code[:200]}...')