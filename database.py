from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, BigInteger
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

# SQLite fayl nomi
DATABASE_URL = "sqlite:///anidreams_updated.db"

Base = declarative_base()
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

class Anime(Base):
    __tablename__ = "animes"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, unique=True, index=True) # Anime nomi
    description = Column(String, nullable=True)
    photo_id = Column(String, nullable=True) # Anime rasmi (poster)
    
    episodes = relationship("Episode", back_populates="anime")

class Episode(Base):
    __tablename__ = "episodes"
    id = Column(Integer, primary_key=True, index=True)
    anime_id = Column(Integer, ForeignKey("animes.id"))
    episode_number = Column(Integer)
    file_id = Column(String) # Telegram video ID
    
    anime = relationship("Anime", back_populates="episodes")

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(BigInteger, unique=True, index=True)
    full_name = Column(String, nullable=True)
    username = Column(String, nullable=True)

class Settings(Base):
    __tablename__ = "settings"
    key = Column(String, primary_key=True, index=True)
    value = Column(String)

class Channel(Base):
    __tablename__ = "channels"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    telegram_id = Column(BigInteger, unique=True)

class MandatoryChannel(Base):
    __tablename__ = "mandatory_channels"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    channel_id = Column(BigInteger)
    channel_url = Column(String)

class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(BigInteger, unique=True)

# Bazani yaratish (birinchi marta ishga tushganda)
def init_db():
    Base.metadata.create_all(bind=engine)