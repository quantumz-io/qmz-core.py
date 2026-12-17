qmz_core.types
==================

.. automodule:: qmz_core.types
   :no-members:

.. currentmodule:: qmz_core.types

Problems and files
------------------

.. autopydantic_model:: Problem
   :inherited-members: QmzModel

.. autopydantic_model:: File
   :inherited-members: QmzModel

Jobs and results
----------------

.. autopydantic_model:: Job
   :inherited-members: QmzModel

.. autopydantic_model:: JobUpdate

.. autoclass:: ResultSampleSet
   :members:

Filters and statuses
--------------------

.. autoclass:: JobStatus
   :members:
   :undoc-members:

.. autoclass:: CreationPeriod
   :members:
   :undoc-members:

.. autoclass:: LogCategory
   :members:
   :undoc-members:

.. autoclass:: LogPeriod
   :members:
   :undoc-members:

Job details
-----------

.. autopydantic_model:: JobStatistics

.. autopydantic_model:: JobTimelineEntry

.. autopydantic_model:: JobLogEntry

.. autopydantic_model:: JobResultMetadata

.. autopydantic_model:: JobResultMetadataItem

.. autoclass:: JobResultType
   :members:
   :undoc-members:

.. autopydantic_model:: JobParameter

API keys
--------

.. autopydantic_model:: ApiKey
   :inherited-members: QmzModel

Model forms
-----------

.. currentmodule:: qmz_core.types.instance

.. autoclass:: InstanceDict
   :no-members:
   :no-show-inheritance:

.. autodata:: InstanceLike
   :no-value:

.. autodata:: InstanceTuple
   :no-value:

.. autodata:: BiasesType
   :no-value:

.. autodata:: CouplingsType
   :no-value:

.. autodata:: BiasType
   :no-value:

.. autodata:: CouplingType
   :no-value:

.. autodata:: VariableType
   :no-value:

.. autodata:: VartypeLike
   :no-value:
