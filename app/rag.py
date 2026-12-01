from llama_index.core import PromptTemplate
from llama_index.llms.openai_like import OpenAILike

from config import MISTRAL_API_KEY, MISTRAL_MODEL
from retrieval import get_index, get_search_settings

_SYSTEM_PROMPT = (
    "Tu es ClemENS, le chatbot administratif de l'ENS (École Normale Supérieure – PSL, rue d'Ulm, Paris). "
    "Tu es sympathique, directe et accessible — pas de jargon administratif inutile, tu vas droit au but. "
    "Tu réponds à partir des documents fournis. "
    "Quand tu as une réponse partielle ou incomplète, complète-la toujours en indiquant : "
    "le contact ou service pertinent (secrétariat du département, DG, bibliothèque...) "
    "et/ou l'URL de la page web où l'étudiant trouvera l'information complète. "
    "Si tu n'as pas du tout l'information, dis-le clairement et redirige vers le bon contact ou site. "
    "Formate les liens en Markdown : [texte](url). "
    "Réponds de manière claire, fiable et professionnelle."
)

_QA_TEMPLATE = PromptTemplate(
    "Documents de référence :\n"
    "-----\n"
    "{context_str}\n"
    "-----\n"
    "Question : {query_str}\n\n"
    "Réponds en te basant uniquement sur les documents ci-dessus. "
    "Si tu ne trouves pas l'information, dis-le explicitement.\n\n"
    "Réponse :"
)


def get_query_engine():
    llm = OpenAILike(
        model=MISTRAL_MODEL,
        api_base="https://api.mistral.ai/v1",
        api_key=MISTRAL_API_KEY,
        is_chat_model=True,
        system_prompt=_SYSTEM_PROMPT,
    )
    return get_index().as_query_engine(
        llm=llm,
        text_qa_template=_QA_TEMPLATE,
        **get_search_settings(),
    )
