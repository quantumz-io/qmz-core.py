qmz_core
============

.. automodule:: qmz_core
   :no-members:

.. automodule:: qmz_core.client
   :no-members:

.. automodule:: qmz_core.errors
   :no-members:

.. currentmodule:: qmz_core

Client
------

.. autoclass:: Qmz
   :members:
   :special-members: __init__, __enter__, __exit__

Current client
--------------

.. autofunction:: use_client

.. autofunction:: get_current_client

.. autofunction:: set_default_client

Access tokens
-------------

.. autofunction:: use_access_token

Errors
------

.. autoexception:: QmzError
   :no-members:

.. autoexception:: APIStatusError
   :no-members:

.. autoexception:: BadRequestError
   :no-members:

.. autoexception:: AuthenticationError
   :no-members:

.. autoexception:: PermissionDeniedError
   :no-members:

.. autoexception:: NotFoundError
   :no-members:

.. autoexception:: ConflictError
   :no-members:

.. autoexception:: UnprocessableEntityError
   :no-members:

.. autoexception:: RateLimitError
   :no-members:

.. autoexception:: InternalServerError
   :no-members:

Warnings
--------

.. autoexception:: ApiKeyExpiryWarning
   :no-members:

.. autoexception:: JobCanceledWarning
   :no-members:
