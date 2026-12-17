Objects
=======

`Job`, `File`, `Problem` and `ApiKey` subclass the types of the same name in
:py:mod:`qmz_core.types` and add the methods that reach the API. The
resources of a `Qmz` client return them.

qmz_core.problems
---------------------

.. automodule:: qmz_core.problems
   :no-members:

.. currentmodule:: qmz_core.problems

.. autopydantic_model:: Problem
   :members:
   :inherited-members: QmzModel

qmz_core.files
------------------

.. automodule:: qmz_core.files
   :no-members:

.. currentmodule:: qmz_core.files

.. autopydantic_model:: File
   :members:
   :inherited-members: QmzModel

qmz_core.jobs
-----------------

.. automodule:: qmz_core.jobs
   :no-members:

.. currentmodule:: qmz_core.jobs

.. autopydantic_model:: Job
   :members:
   :inherited-members: QmzModel

qmz_core.api_keys
---------------------

.. automodule:: qmz_core.api_keys
   :no-members:

.. currentmodule:: qmz_core.api_keys

.. autopydantic_model:: ApiKey
   :members:
   :inherited-members: QmzModel
