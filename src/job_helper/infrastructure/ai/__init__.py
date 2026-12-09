"""Infraestructura de IA: memoria semántica con Mem0 y generador de texto.

Los embeddings van por la API de OpenCode; Mem0 se llama sin inferencia. Los
vectores se guardan en una instancia propia de Qdrant, separada del RAG. El
chat de OpenCode solo lo usa `chat_generator` para adaptar el CV y la carta.
"""
