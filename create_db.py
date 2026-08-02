from app.core.database import engine
from app.models.base import Base
from app.models import User, KnowledgeBase, Document

Base.metadata.create_all(bind=engine)
print("All tables created successfully.")
