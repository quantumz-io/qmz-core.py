qmz_core.client.config
==========================

.. automodule:: qmz_core.client.config
   :no-members:

.. currentmodule:: qmz_core.client.config

.. autoclass:: QMZConfig()
   :members: load_config_environ, load_config_file, name, url_env_vars, token_env_vars
   :no-show-inheritance:

   .. rubric:: Options

   .. traitlets-options:: qmz_core.client.config.QMZConfig
      :hide-default: multipart_upload_thread_count

   .. rubric:: Class attributes and methods

.. autofunction:: load_config

.. autofunction:: generate_py_config_file

.. autodata:: ConfigLike
   :no-value:

   A traitlets ``Config``, a dict of sections, or the path of a JSON or Python
   config file.
