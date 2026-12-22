"""Career families selected for this workspace. Use the same rules at import and review."""
import re

FAMILIES = (
    'AI engineering', 'Machine learning', 'LLM and generative AI', 'NLP', 'Retrieval and RAG',
    'AI agents', 'Forward deployed', 'Applied science and research', 'AI platform and inference',
)
ENGINEER = re.compile(r'\b(?:engineers?|engineering|developers?)\b')
NON_TARGET = re.compile(r'\b(?:head of|sales|account executive|recruiter|product manager|project manager|program manager|director|manager|marketing|support technician|engineering recruiter)\b')
SPECIALTIES = (
    ('AI agents',r'\b(?:agentic|multi[- ]agent|ai agents?)\b'),
    ('Retrieval and RAG',r'\b(?:rag|retrieval[- ]augmented|information retrieval|semantic search)\b'),
    ('NLP',r'\b(?:nlp|natural language processing|computational linguistics)\b'),
    ('LLM and generative AI',r'\b(?:llms?|large language models?|language model|generative ai|gen[- ]?ai|foundation models?)\b'),
    ('AI platform and inference',r'\b(?:mlops|ml ops|(?:ml|ai) (?:platform|infrastructure)|model serving|model inference|inference engineer)\b'),
    ('Machine learning',r'\b(?:machine learning|ml|deep learning|computer vision)\b'),
    ('AI engineering',r'\b(?:ai|artificial intelligence)\b'),
)
SPECIALTIES = [(family,re.compile(pattern)) for family,pattern in SPECIALTIES]
# A generic software/research title needs a concrete AI engineering responsibility.
AI_DUTY = re.compile(
    r'\b(?:build|design|develop|implement|deploy|train|fine[- ]tune|evaluate|optimize)'
    r'(?:s|ed|ing)?\b[^.!?\n]{0,85}\b(?:machine learning (?:models?|pipelines?|systems?)|'
    r'large language models?|llms?|rag pipelines?|retrieval[- ]augmented generation|ai agents?|'
    r'neural networks?|deep learning models?|inference pipelines?)\b',re.I)


def role_family(title, description=''):
    title = ' '.join((title or '').casefold().replace('–','-').split())
    if NON_TARGET.search(title) or re.search(r'\b(?:consultant|data cent(?:er|re) technician|recruitment|accountant)\b',title):
        return ''
    engineer = ENGINEER.search(title)
    if title=='fde': return 'Forward deployed'
    if engineer and re.search(r'\bforward[- ]deployed\b',title):
        return 'Forward deployed'
    specialty = next((family for family,pattern in SPECIALTIES if pattern.search(title)), '')
    research = re.search(r'\b(?:applied (?:ai |ml |machine learning )?scientist|research (?:engineer|scientist))\b',title)
    if research and (specialty or AI_DUTY.search(description or '')):
        return 'Applied science and research'
    if engineer and specialty:
        return specialty
    if re.search(r'\b(?:software|backend|full[- ]stack|platform) (?:engineer|developer)\b',title) and AI_DUTY.search(description or ''):
        return 'AI engineering'
    return ''
