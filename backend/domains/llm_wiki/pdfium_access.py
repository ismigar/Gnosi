"""PDFium requires process-wide serialization, even for different documents."""
from threading import RLock

# Annotation resolvers can re-enter PDFium while a batch owns the lock.
PDFIUM_LOCK = RLock()
