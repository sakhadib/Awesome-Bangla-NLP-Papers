"""What each topic page says, and the angles of the gap map. Everything else on those pages is counted."""

TOPICS = {
    "machine_translation": ("Translation", "Moving meaning between Bangla and other languages, mostly English, from phrase tables in the 2000s to large language models today."),
    "speech": ("Speech", "Teaching machines to hear and speak Bangla: recognition, synthesis, speaker identity and the corpora behind them."),
    "ocr_handwriting": ("OCR and handwriting", "Reading Bangla from images, printed or handwritten. This is where Bangla language technology began, and it is still the largest topic."),
    "sentiment_emotion": ("Sentiment and emotion", "What people feel in Bangla text: opinion, sentiment, emotion, sarcasm and stance."),
    "hate_abuse_misinformation": ("Hate speech and misinformation", "Finding hate, abuse, cyberbullying and fake news in Bangla, much of it written on social media."),
    "information_extraction": ("Information extraction", "Pulling names, relations, events and key phrases out of Bangla text."),
    "question_answering": ("Question answering", "Answering questions in Bangla, from reading comprehension to open retrieval."),
    "generation_summarization": ("Generation and summarization", "Writing Bangla: summaries, paraphrases, dialogue, captions and stories."),
    "text_classification": ("Text classification", "Sorting Bangla text by topic, author, dialect or intent."),
    "core_linguistics": ("Core linguistics", "The grammar under everything else: words, spelling, morphology, tagging, parsing and transliteration."),
    "language_models_representations": ("Language models", "Pretrained models, embeddings and the corpora used to train them."),
    "llm_evaluation": ("LLM evaluation", "How well large language models really handle Bangla: reasoning, culture, bias and safety."),
}

# (name, pattern searched in titles and abstracts)
ANGLES = [
    ("Dialects", r"\b(?:dialect\w*|regional (?:bangla|bengali|language|variet)\w*|chittagong?ian|chattogram\w*|sylheti|noakhal\w+|barishal\w*|rangpuri?|mymensingh\w*)"),
    ("Romanized or code-mixed", r"\b(?:code[- ]?(?:mix|switch)\w*|transliterat\w*|romani[sz]\w*|banglish)"),
    ("Social media", r"\b(?:social media|facebook|youtube|twitter|tweets?|reddit|tiktok)\b"),
    ("News", r"\b(?:news\w*|headlines?)\b"),
    ("Health", r"\b(?:health\w*|medic(?:al|ine)|clinical|patients?|diseases?|biomedical|depressi(?:on|ve)|suicid\w+|covid\S*)\b"),
    ("Education", r"\b(?:educational?|students?|exams?|examinations?|schools?|textbooks?|teachers?)\b"),
    ("Law and government", r"\b(?:legal|laws?|courts?|governments?|governmental|parliament\w*|constitution)\b"),
    ("Finance and shopping", r"\b(?:financ(?:e|es|ial)|e-?commerce|banks?|banking|product reviews?|customers?|stock market)\b"),
    ("Agriculture", r"\b(?:agricultur\w*|farmers?|farming|crops)\b"),
    ("Religion", r"\b(?:religio\w+|islam\w*|quran\w*|hadiths?|hinduism|hindus|communal)\b"),
    ("Gender and bias", r"\b(?:gender\w*|(?:social|cultural|political|stereotypical|gender|religious) bias(?:es)?|stereotyp\w+|misogyn\w*|sexis[mt]|women)\b"),
    ("Literature and culture", r"\b(?:literary|poems?|poetry|poets?|stories|storytelling|novels|idioms?|proverbs?|cultur(?:e|es|al|ally)|folk\w*)\b"),
    ("Accessibility", r"\b(?:sign language|visually impaired|visually challenged|blind (?:people|users?|persons?)|deaf|hearing[- ]impaired|disabilit\w+|dyslexi\w*|braille|speech[- ]impaired)\b"),
]
