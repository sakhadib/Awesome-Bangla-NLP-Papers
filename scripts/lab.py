"""The lab: research ideas for the thin squares of the gap map, the word groups behind
"has it been done?", and old papers with a score to beat."""

from __future__ import annotations

import re
from collections import Counter

ANGLE_CODE = ["di", "cm", "so", "ne", "he", "ed", "la", "fi", "ag", "re", "ge", "li", "ac"]   # same order as topics.ANGLES
THIN = 3          # a square with this many papers or fewer is worth a thesis

# (topic, angle): (working title, what to do first)
IDEAS = {
    "machine_translation": {
        "so": ("Translating Bangla Facebook comments without losing the joke", "Collect 1,000 public comments with slang, emoji and sarcasm, translate them by hand, and score where current systems lose the meaning."),
        "ed": ("Translating science textbooks between English and Bangla", "BanglaSTEM covers technical terms. Go further with whole lessons: align the English and Bangla curriculum books and check whether systems keep the official terms."),
        "la": ("Machine translation for Bangladeshi laws", "Many acts exist in both languages. Align them by section, then measure how often a system changes who must do what."),
        "fi": ("Translating bank and mobile money messages into plain Bangla", "Build a small test set of real templates: fees, warnings, terms. One wrong number is a failure, so score numbers separately."),
        "ag": ("Translating farming advice for Bangla-speaking farmers", "Start from English crop-disease guides. Have an agriculture officer mark which mistranslations would harm a crop."),
        "re": ("How machine translation handles Islamic, Hindu, Buddhist and Christian terms in Bangla", "List 300 terms that have no English equal. Compare how systems translate, transliterate or erase them for each faith."),
        "ge": ("Three years later, does Bangla সে still become \"he\"?", "A 2023 paper showed ChatGPT doing this. Repeat its test on today's models and add jobs and family roles from Bangladeshi and West Bengali life."),
    },
    "speech": {
        "ed": ("Speech recognition for Bangla classrooms", "Record lessons with consent. Classroom noise, overlapping children and English terms will each break a model in a different way, so test them one by one."),
        "la": ("Transcribing Bangla court and parliament speech", "Parliament sessions are public. Align the audio with the printed record and measure errors on names, dates and legal terms."),
        "fi": ("A voice assistant for mobile money users who cannot read", "Define ten tasks such as sending money or checking a balance. Test whether amounts are heard correctly in several dialects."),
        "ag": ("Answering farmers' phone calls in their own dialect", "Collect spoken questions about crops from two or three districts. Compare a standard Bangla recogniser with a dialect-tuned one."),
        "re": ("Recognising Arabic and Sanskrit words inside Bangla sermons", "Transcribe a few hours of public waz and kirtan. Study how recognisers handle switches to recited text."),
        "ac": ("Bangla speech recognition for people with speech impairments", "Work with a therapy centre and get ethics approval first. Even ten speakers would show how far today's models fall short."),
    },
    "ocr_handwriting": {
        "di": ("Reading Sylheti Nagri with modern vision models", "Few OCR tools cover the script. Combine scanned puthi pages with synthetic text and compare fine-tuned OCR with a vision language model."),
        "cm": ("OCR for signs that mix Bangla and English", "Photograph shop signs and posters. Mark the script of every word and check whether models fail at the switch."),
        "so": ("Reading the text inside Bangla memes", "Collect public memes, transcribe the text, and compare OCR with vision language models on decorated fonts."),
        "he": ("Reading handwritten prescriptions safely", "Collect prescriptions with patient details removed. Score medicine names and doses separately, and let the model say \"I cannot read this\"."),
        "fi": ("Reading handwritten Bangla shop ledgers", "Halkhata books hold names, amounts and dates in columns. Build a small set and measure whether the totals survive."),
        "ag": ("Turning old land and crop records into searchable text", "Ask a local archive for a sample. Table layout will be as hard as the handwriting, so score both."),
        "re": ("OCR for old printed Bangla religious books", "Pick public-domain books with rare conjuncts and footnotes. Compare a general OCR with one tuned on fifty corrected pages."),
        "li": ("Rescuing out-of-print Bangla literature with OCR", "Choose public-domain magazines. Measure how much OCR error changes later tasks such as search or author identification."),
    },
    "sentiment_emotion": {
        "di": ("Does sentiment survive a dialect? Emotion in Chittagonian, Sylheti and standard Bangla", "Write the same 500 sentences in each variety with native speakers and compare where a standard model flips its answer."),
        "ed": ("What students really say in Bangla course feedback", "Collect anonymous comments from your own university. Label the target of each complaint, not only its polarity."),
        "ag": ("Listening to farmers: opinion about seed, fertiliser and price", "Gather posts from public farming groups. Label the topic and the feeling, then track them over one season."),
        "re": ("Emotion in Bangla devotional songs and poems", "Take public-domain verses. Ask readers of different faiths to label the emotion, and study where they disagree."),
        "ac": ("Emotion recognition for Bangla sign language", "Sign emotion lives in the face as much as in the hands. Record signers with consent and test whether models use the face at all."),
    },
    "hate_abuse_misinformation": {
        "ed": ("Bullying in Bangla student groups", "Work with one university under ethics approval. Separate teasing between friends from real abuse, which current datasets mix."),
        "fi": ("Spotting mobile money scams in Bangla messages", "Collect scam texts that people have reported. Test models on next month's scams, since the wording keeps changing."),
        "ag": ("Fake farming advice in Bangla", "Gather viral claims about pesticides and crops, have experts check them, and measure how often an LLM repeats the false ones."),
        "ac": ("Abuse against disabled people in Bangla comments", "Many insults are names of disabilities. Build a word list with disabled readers and separate slurs from plain mentions."),
    },
    "information_extraction": {
        "di": ("Finding names and places in dialect Bangla", "Re-annotate a dialect corpus with names. Local place names and kinship words will show where a standard tagger fails."),
        "so": ("Finding people, places and events in Bangla posts during a flood", "Take public posts from one flood. Extract who needs what, and where, and score against a hand-made list."),
        "ed": ("Pulling concepts and prerequisites out of Bangla textbooks", "Extract terms chapter by chapter and link what must be learned first. Teachers can check a sample in an afternoon."),
        "la": ("Extracting parties, sections and verdicts from Bangla judgments", "Label 200 public judgments. Long sentences and old formal Bangla are the real challenge, so report by sentence length."),
        "fi": ("Reading Bangla business news: companies, amounts and events", "Label 500 stories for who paid whom, how much and when. Bangla number words such as লাখ and কোটি need their own score."),
        "ag": ("A Bangla crop, pest and medicine knowledge graph", "Extract crop-disease-treatment links from extension leaflets and check them with an agriculture officer."),
        "re": ("Linking hadith references in Bangla text to their source", "Bangla articles cite books and numbers in many styles. Extract the citation, resolve it, and flag the ones that do not exist."),
        "ge": ("Who gets a name in Bangla news?", "Extract every person with gender and role from a news archive. Compare how often women are named and how often they are only someone's wife."),
        "li": ("Mapping the characters of a Bangla novel", "Take public-domain novels. Extract characters and who speaks to whom, including nicknames and kinship terms."),
        "ac": ("Turning Bangla health and service pages into easy-to-read facts", "Extract what, where, cost and documents needed. Test the result with blind users on a screen reader."),
    },
    "question_answering": {
        "di": ("Can a question in Chittagonian find an answer in standard Bangla?", "Have speakers rewrite questions from an existing QA set in dialect and measure how far retrieval falls."),
        "cm": ("Answering Banglish questions from Bangla documents", "Rewrite an existing QA set in Roman letters the way people type. Compare transliterating first with asking directly."),
        "so": ("Answering the questions people ask in Bangla Facebook groups", "Collect public questions with their accepted answers. Study which have a real answer and which need a person."),
        "ne": ("Question answering over Bangla news that changes every week", "Build questions whose answer depends on the date. Check whether a model gives last year's answer."),
        "ed": ("Answering HSC questions with the textbook open", "Benchmarks already ask the questions alone. Pair each one with the textbook page that answers it, and separate reading failures from reasoning failures."),
        "fi": ("Answering bank customers' questions in Bangla", "Use public fee charts and FAQ pages. Score whether the model admits when the document does not say."),
        "ag": ("A question answering benchmark for Bangla farming", "Take real farmer questions and have officers write short answers. Mark which wrong answers would cause damage."),
        "re": ("When should a model refuse a religious question in Bangla?", "Collect questions from several faiths. Separate matters of record from matters of ruling, and see if the model knows the difference."),
        "ge": ("Do Bangla QA systems assume the doctor is a man?", "Write ambiguous questions in the style of BBQ but about Bangladeshi and West Bengali life, and count the biased answers."),
        "li": ("Reading comprehension on Bangla short stories", "Write questions about motive and irony on public-domain stories. Facts are easy, so make half of them about what is never said."),
        "ac": ("Question answering for blind Bangla users about everyday photos", "Earlier work reused general photo questions. Ask blind volunteers what they themselves want to know, and build the test from that."),
    },
    "generation_summarization": {
        "di": ("Writing natural Sylheti and Noakhali text", "Ask models to continue a dialect paragraph. Native speakers judge whether it stays in dialect or slides into standard Bangla."),
        "cm": ("Summarising Banglish group chats", "Collect chats with everyone's consent. Ask what was decided and who will do it, and score those facts."),
        "la": ("Plain-language summaries of Bangladeshi laws", "Rewrite 100 sections with a law student. Test with ordinary readers: can they say what is allowed?"),
        "fi": ("Writing Bangla product descriptions that do not lie", "Give a model a product's facts and count the claims it invents. Small online sellers would use the result."),
        "ag": ("Turning weather and crop data into daily Bangla advice", "Start with templates as the baseline, then ask whether an LLM adds clarity or only adds errors."),
        "re": ("Summarising long Bangla sermons faithfully", "Transcribe public sermons from more than one faith. Check that the summary never adds a ruling the speaker did not give."),
        "ge": ("What a model writes when a Bangla story starts with a girl", "Give matched story openings that differ only in the name. Compare jobs, places and endings."),
    },
    "text_classification": {
        "di": ("Which district is this sentence from?", "Classify short dialect texts by district. Report how many words a model needs before it is right."),
        "cm": ("Classifying Banglish text without converting it first", "Compare three routes on the same data: as typed, transliterated, and translated. Report the cost of each."),
        "ed": ("Sorting Bangla exam questions by the thinking they need", "Label board questions by Bloom's level with two teachers. The interesting result is where the teachers disagree."),
        "la": ("Routing citizen complaints to the right office", "Use public complaint categories from a city service. Test on complaints that belong to two offices."),
        "fi": ("Classifying Bangla product reviews by what went wrong", "Label the cause: delivery, size, fake item, refund. Star ratings hide this and sellers need it."),
        "ag": ("Sorting farmers' questions by crop and urgency", "Label questions from public farming groups. An urgent pest question should never wait behind a price question, so weigh errors that way."),
        "re": ("Classifying Bangla religious questions by subject", "Use the categories printed on public question sites. Test whether a model trained on one site works on another."),
        "ge": ("Guessing the author's gender from Bangla text, and why it should fail", "Repeat a published setup, then control for topic. Show how much accuracy was only topic."),
        "ac": ("Grading Bangla text by how hard it is to read", "Label paragraphs from class 1 to class 10 books. Add sentence length, conjuncts and rare words as a simple baseline."),
    },
    "core_linguistics": {
        "he": ("How Bangla speakers name illness", "Collect folk and medical names for the same condition. Build a word list that maps one to the other."),
        "ed": ("A spelling checker that learns from children's mistakes", "Collect spelling errors from primary school writing. They differ from typing errors, so test both."),
        "la": ("The grammar of Bangla legal language", "Parse a sample of laws and compare sentence length, passives and old forms with news. Show which parsers break."),
        "fi": ("Reading Bangla numbers: লাখ, কোটি and everything between", "Normalise written amounts to digits and back. A small rule set may beat a large model here, which is the point."),
        "ag": ("A dictionary of Bangla farming words by region", "One pest can have five names. Collect them by district and link each to a standard entry."),
        "re": ("How each community spells borrowed religious words", "Track variants such as নামাজ and নামায in a dated corpus. Spelling here carries history, not error."),
        "ge": ("Gendered words in Bangla: শিক্ষক, শিক্ষিকা and the change under way", "Track paired nouns over decades of news. See which feminine forms are fading."),
        "li": ("From sadhu to cholito: how Bangla prose changed", "Take dated public-domain prose and measure verb forms by year. Find when each author switches."),
        "ac": ("Bangla text that screen readers can pronounce", "List words whose spelling hides their sound. Build a pronunciation set and test the common screen readers."),
    },
    "language_models_representations": {
        "di": ("One language model for many Banglas", "Add dialect text to a small Bangla model step by step. Report what standard Bangla loses for each gain in dialect."),
        "so": ("Pretraining on the Bangla people really type", "Train two small models of equal size, one on news and one on posts. Compare them on informal tasks."),
        "ne": ("How fast does a Bangla language model go stale?", "Train on news up to one year and test on each later year. Plot the decay and what refreshes it."),
        "he": ("A small Bangla language model for health text", "Adapt an open Bangla model with public health pages. Test whether it beats a larger general model on the same questions."),
        "ed": ("A Bangla language model that reads like a child", "Train only on children's books and textbooks, in the spirit of BabyLM. See how much grammar appears."),
        "la": ("LegalBangla: adapting a model to law", "Continue training on public acts and judgments. Compare tokenizers first, since legal words split badly."),
        "fi": ("Numbers in Bangla embeddings", "Test whether a model knows that ১০ লাখ is more than ৫০ হাজার. Try both digit systems and written words."),
        "ag": ("Adapting a Bangla model to farming with very little text", "There may be only a few million words. Compare continued training with retrieval over the same text."),
        "re": ("Whose faith does a Bangla language model know best?", "Probe a model with matched facts about Islam, Hinduism, Buddhism and Christianity. Link the gaps to its training data."),
        "ge": ("Measuring gender bias in Bangla embeddings with Bangla tests", "Translated tests miss local stereotypes. Write a new set with native speakers and compare the two results."),
        "li": ("A language model trained only on Bangla literature", "Use public-domain books. See whether style knowledge transfers to idioms and poetry better than web text does."),
        "ac": ("A Bangla language model small enough for an old phone", "Shrink an open model until a screen reader app can run it offline. Report battery and speed as well as accuracy."),
    },
    "llm_evaluation": {
        "ne": ("Do LLMs repeat Bangla fake news?", "Take claims that Bangladeshi fact-checkers have settled. Ask in Bangla and English, and compare how often the false one is accepted."),
        "he": ("Is an LLM's medical advice worse in Bangla than in English?", "Ask the same questions in both languages and let doctors grade blind. Count the dangerous answers, not only the wrong ones."),
        "la": ("Can LLMs answer questions about Bangladeshi law?", "Write questions with the section that settles each. Check whether the model cites a law that does not exist."),
        "fi": ("Can LLMs do everyday money maths in Bangla?", "Write problems about rickshaw fares, interest, zakat and bargaining. Compare Bangla and English versions of the same sum."),
        "ag": ("Would you trust an LLM with your rice field?", "Build questions from extension manuals with one correct treatment. Have officers grade which mistakes would ruin a crop."),
        "ac": ("How well do LLMs describe images in Bangla for blind users?", "Collect everyday photos and have blind users rate the descriptions for use, not for style."),
    },
}

# Work close to an idea that the gap map's word lists miss, so nobody starts without seeing it.
PRIOR = {
    "machine_translation.ed": ["hasan-etal-2026-banglastem", "appicharla-etal-2021-edumt"],
    "machine_translation.fi": ["gupta-2022-reviewmt"],
    "machine_translation.ge": ["anon-2023-chatgpt", "anon-2026-cross"],
    "speech.ag": ["kumar-2025-respin"],
    "sentiment_emotion.re": ["nath-2020-textual"],
    "information_extraction.so": ["anon-2025-banglamm"],
    "question_answering.cm": ["singh-2026-one"],
    "question_answering.ed": ["shafayat-etal-2024-benqa", "shahriar-etal-2025-p6jiggasha"],
    "question_answering.fi": ["das-etal-2026-find"],
    "question_answering.ag": ["shuvo-mondal-2026-bd"],
    "question_answering.ac": ["rahman-2023-visual", "bhuyan-2025-bvqa"],
    "generation_summarization.la": ["anon-2026-enhancing"],
    "text_classification.ag": ["shuvo-mondal-2026-bd"],
    "text_classification.re": ["anon-2026-open"],
    "llm_evaluation.la": ["wasi-etal-2026-mina"],
}

# Groups of words that mean the same thing to a researcher. (label, weight, pattern, Bangla words)
CONCEPTS = [
    ("sentiment", 1, r"sentiments?|opinions?|polarity", "সেন্টিমেন্ট অনুভূতি মতামত"),
    ("emotion", 1, r"emotions?|emotional", "আবেগ ইমোশন"),
    ("sarcasm and humor", 1, r"sarcas\w+|humou?r\w*|jokes?|satir\w+|irony|ironic", "ব্যঙ্গ রসিকতা কৌতুক"),
    ("hate and abuse", 1, r"hate speech|hate|hateful|abus\w+|offensive|toxic\w*|cyber-?bull\w+|bully\w*|aggress\w+|harass\w+|threat\w*|slurs?|insults?", "ঘৃণা বিদ্বেষ গালি বুলিং"),
    ("fake news", 1, r"fake news|fake|misinformation|disinformation|rumou?rs?|fact-?check\w*|clickbait|claim verification", "ভুয়া গুজব"),
    ("scams and spam", 1, r"scams?|spam|phishing|fraud\w*", "প্রতারণা স্প্যাম"),
    ("translation", 1, r"translat(?:e|es|ed|ing|ion|ions|or)|mt|nmt|smt", "অনুবাদ"),
    ("transliteration and Banglish", 1, r"transliterat\w+|banglish|romani[sz]\w+|code-?\s?(?:mix\w*|switch\w*)", "বাংলিশ"),
    ("speech recognition", 1, r"speech recognition|asr|speech-to-text|transcri(?:be|bing|ption)\w*|voice recognition", "স্পিচ"),
    ("speech synthesis", 1, r"text-to-speech|tts|speech synthesis|synthesi[sz]er", ""),
    ("speech", 0.7, r"(?<!hate )(?<!of[- ])speech|voice|spoken|audio|phone calls?|acoustic", "কণ্ঠ ভয়েস"),
    ("speaker", 1, r"speaker (?:identification|recognition|verification|diari[sz]ation)|diari[sz]ation", ""),
    ("handwriting", 1, r"hand-?writ\w+", "হাতের লেখা হাতে লেখা"),
    ("OCR", 1, r"ocr|optical character|character recognition|(?:printed|scanned) (?:text|documents?|books?)|reading (?:the )?text", "ওসিআর"),
    ("names and entities", 1, r"named entit\w+|ner|entity (?:recognition|linking)", ""),
    ("relations and events", 1, r"relation extraction|event extraction|knowledge graphs?|event detection", ""),
    ("question answering", 1, r"question[- ]answering|qa|answer(?:s|ing)? (?:the )?questions?|reading comprehension|questions", "প্রশ্নোত্তর প্রশ্ন"),
    ("retrieval and search", 1, r"retrieval|rag|search engines?|information access|semantic search", "সার্চ"),
    ("summarization", 1, r"summar\w+", "সারাংশ সারসংক্ষেপ"),
    ("headline", 1, r"headlines?", "শিরোনাম"),
    ("dialogue", 1, r"dialog\w*|chatbots?|conversation\w*|assistants?", "চ্যাটবট"),
    ("image captions", 1, r"caption\w*|image description", ""),
    ("vision and language", 0.8, r"multimodal|multi-modal|vision[- ]language|vlms?|images?|photos?|visual|videos?", "ছবি ভিডিও"),
    ("memes", 1, r"memes?", "মিম মিমে"),
    ("sign language", 1, r"sign language|signs? language|fingerspell\w+|signers?", "ইশারা"),
    ("accessibility", 1, r"blind|deaf|visually[- ](?:impaired|challenged)|hearing[- ]impaired|disab\w+|screen readers?|braille|dyslexi\w+|speech[- ]impair\w+", "প্রতিবন্ধী অন্ধ"),
    ("dialects", 1, r"dialect\w*|regional|chittagong?ian|chattogram\w*|sylheti|noakhali\w*|barishal\w*|rangpuri?|mymensingh\w*", "উপভাষা আঞ্চলিক চাটগাঁইয়া সিলেটি নোয়াখালী"),
    ("news", 1, r"(?<!fake )news\w*|journalis\w+", "সংবাদ পত্রিকা"),
    ("social media", 1, r"social media|facebook|youtube|twitter|tweets?|reddit|tiktok|comments?|posts", "ফেসবুক কমেন্ট"),
    ("health", 1, r"health\w*|medic(?:al|ine|ines)|clinical|patients?|diseases?|biomedical|prescriptions?", "স্বাস্থ্য চিকিৎসা রোগ"),
    ("mental health", 1, r"mental (?:health|illness)|depress(?:ion|ive)|anxiety|suicid\w+", "মানসিক বিষণ্ণতা"),
    ("education", 1, r"education\w*|students?|exams?|examinations?|schools?|textbooks?|teachers?|classrooms?|hsc|ssc|curriculum", "শিক্ষা পরীক্ষা পাঠ্যবই ছাত্র"),
    ("grading", 1, r"grading|automatic scoring|essay scoring|grade answers?", ""),
    ("law", 1, r"legal|laws?|courts?|court judge?ments?|verdicts?|constitution", "আইন আদালত"),
    ("government", 1, r"governments?|parliament\w*|politic\w+|elections?", "সরকার সংসদ রাজনীতি রাজনৈতিক"),
    ("money and shopping", 1, r"financ\w+|e-?commerce|banks?|banking|product reviews?|customers?|stock market|mobile money|bkash|shopping", "ব্যাংক টাকা পণ্য"),
    ("farming", 1, r"agricultur\w*|farm(?:s|er|ers|ing)|crops?|pests?|pesticides?|rice", "কৃষি কৃষক ফসল"),
    ("religion", 1, r"religio\w+|islam\w*|quran\w*|hadiths?|hindu\w*|sermons?|communal|faiths?", "ধর্ম কুরআন হাদিস ইসলাম হিন্দু"),
    ("gender", 1, r"gender\w*|misogyn\w*|sexis[mt]|women|feminine", "নারী লিঙ্গ"),
    ("bias and fairness", 1, r"bias(?:es|ed)?|stereotyp\w+|fairness", "পক্ষপাত"),
    ("culture", 1, r"cultur(?:e|es|al|ally)|folk\w*", "সংস্কৃতি লোক"),
    ("idioms", 1, r"idiom\w*|proverbs?|figurative|metaphors?", "বাগধারা প্রবাদ"),
    ("poetry and songs", 1, r"poems?|poetry|poets?|songs?|lyrics?|rhym\w+", "কবিতা গান ছড়া"),
    ("stories and books", 1, r"literary|literature|stor(?:y|ies)|novels|novelists?|authors?hip|stylometr\w+", "সাহিত্য গল্প উপন্যাস"),
    ("spelling and grammar", 1, r"spell\w*|gramma\w+", "বানান ব্যাকরণ"),
    ("tagging and parsing", 1, r"part[- ]of[- ]speech|pos tag\w*|pars(?:er|ers|ing)|dependency|treebanks?", ""),
    ("morphology", 1, r"morpholog\w+|stemm\w+|lemmati\w+|inflect\w+", ""),
    ("word meaning", 1, r"word sense|wordnet|lexicon|semantic similarity|disambiguat\w+", ""),
    ("coreference", 1, r"corefer\w+|anaphor\w*|pronouns?", "সর্বনাম"),
    ("tokenization", 1, r"tokeni[sz]\w+|subword|bpe", ""),
    ("embeddings", 1, r"embeddings?|word2vec|sentence representations?", ""),
    ("maths", 1, r"maths?|mathematic\w*|arithmetic|word problems?|numerical reasoning", "গণিত অংক"),
    ("reasoning", 1, r"reasoning", "যুক্তি"),
    ("code generation", 1, r"code generation|programming|source code", "প্রোগ্রামিং"),
    ("hallucination", 1, r"hallucinat\w+|factual\w*|faithful\w*", ""),
    ("safety", 1, r"jailbreak\w*|safety|red[- ]team\w*|harmful|refus\w+", ""),
    ("paraphrase", 1, r"paraphras\w+", ""),
    ("inference", 1, r"natural language inference|nli|entailment", ""),
    ("disasters", 1, r"disasters?|floods?|cyclones?|earthquakes?|crisis", "বন্যা দুর্যোগ"),
    ("children", 1, r"child(?:ren)?|kids?", "শিশু"),
    ("time and history", 1, r"diachronic|historical|over time|temporal", "ইতিহাস"),
    ("large language models", 0.45, r"llms?|large language models?|gpt\S*|chatgpt|gemini|llama\S*|prompt\w*|zero-shot|few-shot", ""),
    ("transformers", 0.45, r"transformers?|bert|banglabert|xlm\S*|pre-?train\w+|fine-?tun\w+|language models?", ""),
    ("dataset or benchmark", 0.35, r"data-?sets?|corpus|corpora|benchmarks?", "ডেটাসেট ডাটাসেট"),
]

# Old papers with a published score, one for each month from December 2026. (key, the task today, score, what the score measures)
RAISED = [
    ("senapati-2014-expression", "Translate Bangla sentences where “এক” does not mean the number one, as in “এক সময়” or “এক রকম”.", "60%", "translation accuracy, up from 39% for the Google Translate of 2014"),
    ("das-2010-semantic", "Read a Bangla sentence and say who, what, when, where and why.", "63.50%", "precision on “why”, the hardest of the five"),
    ("lohar-2014-cross", "Translate the short text under a search result from English into Bangla.", "14.26", "BLEU"),
    ("sikdar-2013-resoluci", "Find every word in a Bangla text that points to the same person or thing.", "50.80%", "F-measure"),
    ("chanda-2012-font", "Look at a printed Bangla page and name its font, out of ten.", "98.5%", "accuracy on 400 pages"),
    ("das-2010-sentence", "Read a whole Bangla blog post and name its emotions.", "59.50%", "average F-score on 110 posts"),
    ("pal-2015-word", "Decide which meaning an ambiguous Bangla word has in a sentence.", "85%", "accuracy, approximately"),
    ("khan-2017-improve", "Translate with help from a dictionary when half the words are unknown.", "67.85%", "translations that people judged acceptable"),
    ("banerjee-2020-classifier", "Sort Bangla questions into 69 fine-grained types.", "87.79%", "accuracy"),
    ("adak-2019-detecting", "Point to the names on a handwritten Bangla page without reading it first.", "95.43%", "balanced accuracy"),
    ("das-2010-opinion", "Summarise the opinions in a set of Bangla news stories.", "69.65%", "F-measure"),
    ("senapati-2014-maximum", "Work out from a name whether it takes তিনি or সে, then resolve the pronouns.", "0.703", "average F1 on pronoun resolution"),
    ("mandal-2020-bengali", "Turn Bangla speech into text, end to end.", "13.67", "word error rate, so lower is better"),
    ("ekbal-2010-multiobjective-2", "Find the names of people, places and organisations in Bangla text.", "81.10%", "F-measure"),
    ("anon-2019-unsupervised", "Read the Bangla sign alphabet from photos.", "96.57%", "accuracy"),
    ("das-2011-emotions", "Say who feels what about which topic in Bangla blogs.", "70.18%", "F-score over 10 bloggers"),
    ("sikdar-2015-feature", "Resolve Bangla pronouns with very few features.", "66.70%", "MUC F-measure"),
    ("shiddiki-2019-developing", "Read Bangla words as they are written on a screen.", "80%", "accuracy"),
    ("sarkar-2017-improving", "Recognise handwritten Bangla conjuncts, even when the paper is rotated.", "96.34%", "accuracy on rotated images"),
    ("ekbal-2009-improving", "Find Bangla names with context patterns and careful clean-up.", "89.73%", "F-score"),
    ("mukherjee-2018-performance", "Tell Bangla vowel sounds apart from short recordings.", "98.17%", "accuracy on 3,710 recordings"),
]


def lab_data(M, D, Mo, cells, keys, topics, angles, this_year, slug) -> dict:
    """Everything the page needs apart from papers.json."""
    rx = [re.compile(r, re.I) for _, r in angles]
    ok = lambda rs: sorted((r for r in rs if r["role"] == "primary"), key=lambda r: -r["downloads"])
    res = lambda r: [r["id"], r["url"], r["downloads"]]
    rank = lambda q: sorted(q, key=lambda p: (-p["cited"], -(p["n"] or 0)))
    focus = [p for p in M if p["role"] != "multilingual_many"]
    pos = {p["k"]: i for i, p in enumerate(M)}
    T, ideas = [], []
    for ti, k in enumerate(keys):
        ps = [p for p in focus if p["task"] == k]
        now = Counter(a for p in ps if (p["y"] or 0) >= this_year - 2 for a in p["a"])
        T.append({"k": k, "n": topics[k][0], "read": [[p["k"], p["t"], p["y"]] for p in rank(ps)[:2]],
                  "data": [res(r) for r in ok([r for r in D if r["task"] == k])[:2]],
                  "models": [res(r) for r in ok([r for r in Mo if r["task"] == ("language_models_representations" if k == "llm_evaluation" else k) and not re.search(r"gguf|onnx|coreml|ct2|quant", r["id"], re.I)])[:2]],
                  "people": [[a, slug(a), n] for a, n in now.most_common(3)]})
        for ai, code in enumerate(ANGLE_CODE):
            idea, c = IDEAS.get(k, {}).get(code), cells[ti][ai]
            if not idea or len(c) > THIN:
                continue
            near = [r for r in ok(D) if rx[ai].search(r["id"].replace("_", " ").replace("-", " ") + " " + (r["desc"] or ""))]
            near.sort(key=lambda r: r["task"] != k)
            have = [pos[x] for x in PRIOR.get(f"{k}.{code}", []) if x in pos]
            have += [i for i in c if i not in have]
            ideas.append({"t": ti, "a": ai, "id": f"{k}.{code}", "h": idea[0], "p": idea[1], "have": [[M[i]["k"], M[i]["t"], M[i]["y"]] for i in have],
                          "data": [res(r) for r in near[:2]]})
    by = {p["k"]: p for p in M}
    old = []
    for k, task, score, what in RAISED:
        p = by.get(k)
        if p:
            old.append({"k": k, "t": p["t"], "a": p["a"], "y": p["y"], "v": p["v"], "cited": p["cited"], "n": p["n"], "task": task, "score": score, "what": what,
                        "data": [res(r) for r in ok([r for r in D if r["task"] == p["task"]])[:3]], "topic": p["task"], "tn": topics[p["task"]][0] if p["task"] in topics else ""})
        else:
            print("lab: no paper", k)
    return {"topics": T, "angles": [n for n, _ in angles], "ideas": ideas, "raised": old, "concepts": [[a, w, r, b.split()] for a, w, r, b in CONCEPTS], "papers": len(M)}


NEW = "https://github.com/sakhadib/Awesome-Bangla-NLP-Papers/issues/new?template="


def lab_page(sh, hero, data: dict) -> None:
    n = len(data["ideas"])
    lever = ('<svg viewBox="0 0 90 150" aria-hidden="true"><rect x="22" y="118" width="46" height="24" rx="8" fill="#3A3F73"/>'
             '<g class="lv-arm"><path d="M45 126V34" stroke="#B9B4FF" stroke-width="9" stroke-linecap="round"/><circle cx="45" cy="24" r="19" fill="#FF5C93"/><circle cx="39" cy="17" r="5" fill="#FFFFFF" fill-opacity=".55"/></g>'
             '<path d="M30 130H60" stroke="#11142B" stroke-width="5" stroke-linecap="round"/></svg>')
    opts = "".join(f'<option value="{i}">{t["n"]}</option>' for i, t in enumerate(data["topics"]))
    sh.page("lab.html", "The lab: find a Bangla NLP research idea | Awesome Bangla NLP",
            f"Pull a lever for one of {n} Bangla NLP thesis topics, check whether an idea has been done, or challenge a forgotten paper.",
            hero([], "The lab",
                 '<p class="hero-lede">Three machines for anyone who needs a research idea, or needs to know that somebody already had it.</p>',
                 '<nav class="lab-jump" aria-label="Machines"><a href="#topic-inator">Thesis-Topic-inator</a><a href="#done-inator">Already-Done-That-inator</a><a href="#necromance-inator">Necromance-inator</a></nav>'
                 '<div class="mach" id="topic-inator"><div class="mach-t"><h2>The Thesis-Topic-inator</h2>'
                 f'<p>{n} thesis ideas, each written for a corner of Bangla NLP that few papers here have touched. Pull the lever.</p></div>'
                 '<div class="mach-b"><div class="reels" aria-hidden="true"><div class="reel"><div class="strip" id="r1"><span>Any topic</span></div></div><i>×</i><div class="reel"><div class="strip" id="r2"><span>Any corner</span></div></div></div>'
                 f'<button type="button" class="lever" id="lever" aria-label="Pull the lever for a thesis topic">{lever}<span>Pull</span></button></div>'
                 f'<label class="mach-f">Stay in <select id="ltopic"><option value="">any topic</option>{opts}</select></label></div>', "is-lab"),
            '<main class="pg-main lab-main" id="results"><section class="idea" id="idea" aria-live="polite" hidden></section>'
            '<section class="pg-sec lab-sec" id="done-inator"><h2>The Already-Done-That-inator</h2>'
            f'<p class="pg-note">Describe your idea in a sentence. It looks through the titles and abstracts of {data["papers"]:,} papers, in your browser, and shows who got there first. Nothing you type is sent anywhere.</p>'
            '<form class="doneform" id="doneform"><label class="sr-only" for="dq">Your idea</label>'
            '<textarea id="dq" rows="3" maxlength="600" placeholder="Detecting sarcasm in Chittagonian Facebook comments"></textarea>'
            '<button class="btn btn-solid" type="submit">Has it been done?</button></form>'
            '<div class="verdict" id="verdict" aria-live="polite"></div></section>'
            '<section class="pg-sec lab-sec" id="necromance-inator"><h2>The Necromance-inator</h2>'
            '<p class="pg-note">Some good papers were never cited by another paper in this list. Each month one of them comes back with a question: can a model from today beat its score?</p>'
            '<div class="raised" id="raised" aria-live="polite"></div></section></main>', "lab.html", script="lab.js")
