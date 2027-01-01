"""Use the Windows certificate chain builder for launcher HTTPS requests."""
import ssl
import sys
import urllib.request


def configure_https():
    if sys.platform != 'win32':
        return
    import truststore
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
        raise RuntimeError('Windows certificate verification is unavailable.')
    # All launcher transfers use urllib, including the updater. Keep the
    # normal proxy, redirect, hostname and release identity checks.
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context))
    urllib.request.install_opener(opener)
