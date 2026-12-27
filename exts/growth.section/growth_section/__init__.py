try:
    import omni.ext
except ImportError:
    pass  # Standalone OpenUSD
else:
    from .extension import Extension
