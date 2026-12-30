class BridgeError(Exception):
    def __init__(self, code, message, *, details=None, retryable=False):
        super().__init__(message)
        self.code, self.details, self.retryable = code, details or {}, retryable

    def as_dict(self):
        return {'code': self.code, 'message': str(self), 'details': self.details,
                'retryable': self.retryable}
